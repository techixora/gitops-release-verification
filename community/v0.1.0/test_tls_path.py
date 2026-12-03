import copy
import datetime as dt
import hashlib
import http.server
import json
from pathlib import Path
import ssl
import subprocess
import tempfile
import threading
import unittest
from urllib.parse import urlsplit

def dg(b):
    return "sha256:" + hashlib.sha256(b).hexdigest()

class TLSIntegration(unittest.TestCase):
    def test_job_entrypoint_over_tls(self):
        fixture = json.loads(Path("healthy.json").read_text())
        a, s = fixture["approval"], fixture["samples"][0]
        s = copy.deepcopy(s)
        app, dep, pods = s["application"], s["deployment"], s["pods"]
        encode = lambda x: json.dumps(x, separators=(",",":")).encode()
        plat = {}
        registry = {}
        index = {"schemaVersion":2,"manifests":[]}
        exercise = dt.datetime.now(dt.timezone.utc)
        stamp = lambda delta: (exercise+dt.timedelta(seconds=delta)).isoformat().replace("+00:00","Z")
        for key in a["platforms"]:
            os, arch = key.split("/")
            config = dg(("config:"+arch).encode())
            m = encode({"schemaVersion":2,"config":{"digest":config},"layers":[]})
            manifest = dg(m)
            registry[manifest] = m
            index["manifests"].append({"digest":manifest,"platform":{"os":os,"architecture":arch}})
            plat[key] = {"manifest":manifest,"config":config}
        index = encode(index)
        a.update(index=dg(index),platforms=plat,after=stamp(-25),deadline=stamp(85),release_marker="fixture-build-A")
        registry[dg(index)] = index
        app["status"]["reconciledAt"] = stamp(-10)
        app["metadata"]["resourceVersion"] = dep["metadata"]["resourceVersion"] = "1"
        nodes = {}
        for i,pod in enumerate(pods):
            os, arch = pod["node_platform"].split("/")
            name = f"node-{i}"
            pod.setdefault("spec",{})["nodeName"] = name
            pod["status"]["containerStatuses"][0]["imageID"] = "containerd://"+plat[pod["node_platform"]]["config"]
            nodes[name] = {"metadata":{"name":name},"status":{"nodeInfo":{"operatingSystem":os,"architecture":arch}}}
        rs = [{"metadata":{"uid":uid,"ownerReferences":[{"controller":True,"kind":"Deployment","uid":dep["metadata"]["uid"]}]}}
              for uid in s["replica_sets"]]
        token = "fixture-token-exact-read-only"
        reads = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_GET(self):
                u = urlsplit(self.path)
                reads.append((u.path,u.query))
                if u.path.startswith("/v2/"):
                    self.assert_no_cluster_auth()
                    body = registry[u.path.split("/")[-1]]
                elif u.path == "/version":
                    self.assert_no_cluster_auth()
                    body = encode({"release_id":a["release_marker"]})
                elif self.headers.get("Authorization") == "Bearer "+token:
                    if "/applications/" in u.path: body=encode(app)
                    elif "/deployments/" in u.path: body=encode(dep)
                    elif u.path.endswith("/replicasets"): body=encode({"items":rs,"metadata":{}})
                    elif u.path.endswith("/pods"): body=encode({"items":pods,"metadata":{}})
                    elif "/nodes/" in u.path: body=encode(nodes[u.path.split("/")[-1]])
                    else: return self.send_error(404)
                else:
                    return self.send_error(403)
                self.send_response(200)
                self.send_header("Content-Type","application/json")
                self.send_header("Content-Length",str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def assert_no_cluster_auth(self):
                if self.headers.get("Authorization") is not None:
                    raise AssertionError("cluster credential sent outside API")

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            cert, key = path/"cert", path/"key"
            subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
                            "-keyout",str(key),"-out",str(cert),"-days","1",
                            "-subj","/CN=localhost","-addext","subjectAltName=IP:127.0.0.1"],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
            context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert,key)
            with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
                server.socket = context.wrap_socket(server.socket,server_side=True)
                base=f"https://127.0.0.1:{server.server_port}"
                a["repository"]=base.removeprefix("https://")+"/test/image"
                c = next(c for c in dep["spec"]["template"]["spec"]["containers"] if c["name"] == a["container"])
                c["image"]=a["repository"]+"@"+a["index"]
                t={k:a[k] for k in ("app","app_namespace","deployment","namespace","container","repository")}
                t.update(server=base,nodes=list(nodes),registry_ca_file=str(cert),app_ca_file=str(cert),
                         release_marker_url=base+"/version")
                (path/"target").write_bytes(encode(t))
                (path/"approval").write_bytes(encode(a))
                (path/"token").write_text(token)
                thread = threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    proc=subprocess.run(["python3","-EBs","community.py",
                        "--target",str(path/"target"),"--approval",str(path/"approval"),
                        "--token-file",str(path/"token"),"--ca-file",str(cert)],capture_output=True,timeout=30)
                    self.assertEqual(proc.returncode,0,proc.stdout[:1200]+proc.stderr[:1200])
                    subprocess.run(["python3","extract-reports.py",str(path/"outputs")],input=proc.stdout,check=True)
                    doc=json.loads((path/"outputs/report.json").read_bytes())
                    self.assertEqual(doc["checks"],{"registry":"match","app_response":["match","match"]})
                    self.assertNotIn(token,proc.stdout.decode())
                    stamps=[query for p,query in reads if p=="/version"]
                    self.assertEqual(len(set(stamps)),2)
                    lines=subprocess.check_output(["pdftotext",str(path/"outputs/report.pdf"),"-"]).decode()
                    self.assertIn("Outcome: PASS",lines)
                finally:
                    server.shutdown()
                    thread.join()
