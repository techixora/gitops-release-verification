# Community Edition distribution notices

Tech Ixora GitOps Release Verification Community Edition is free to use for verification of a single non-production Argo CD application. The Tech Ixora verifier is distributed in compiled form; its private implementation is not part of this release. The setup helpers and examples are separate from the verifier. This notice does not restrict any rights granted under the applicable third-party licenses.

## Third-party software and corresponding source

- The Linux x86-64 image uses the official Python 3.12 slim Debian Bookworm base pinned at sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258. Its Debian copyright and license files remain in the image under /usr/share/doc and /usr/share/common-licenses.
- Python 3.12.15 is distributed under the included Python license. Its upstream release source is at https://www.python.org/downloads/release/python-31215/.
- pip 25.0.1 is inherited from the official base. See the pip license and the upstream release at https://pypi.org/project/pip/25.0.1/.
- The build used Cython 3.1.6. The final image does not install the Cython compiler or toolchain. The Cython license accompanies the compiled output.
- The accompanying Debian source archive provides the matching public Debian source packages for the image's Debian components. The package inventory and exact source manifest identify the binary/source versions, original Debian Snapshot locations and checksums. These are upstream third-party sources, not Tech Ixora's private implementation.
- Kubernetes, Argo CD, the demo app and demo certificates are not bundled with the verifier.
