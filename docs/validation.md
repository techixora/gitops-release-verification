# Verification performed

The exact Linux x86-64 image was pulled by digest from an isolated test registry and used with the setup helpers on Kubernetes 1.36.1 (Kind) and Argo CD 3.3.19. The approved release passed, an independently built stale release was rejected, and each produced a readable PDF and separate JSON. Allowed reads and denied Secret access, workload writes and out-of-scope Pod reads were tested. Both Jobs and the test cluster were cleaned up. This is a tested environment, not a requirement to use Kind or a compatibility claim for untested platforms.
