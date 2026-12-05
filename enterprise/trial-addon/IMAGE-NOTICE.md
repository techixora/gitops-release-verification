# Enterprise Trial image notices

Copyright © 2026 Tech Ixora LLC. This notice accompanies the compiled Enterprise
pilot for invited evaluation of one authorized staging app and namespace.
Public image access does not itself grant any Enterprise usage entitlement.
See the [Tech Ixora Enterprise terms](../release-gate/LICENSE.md) and the terms
of the issued trial license. Nothing here restricts rights granted by
applicable third-party licenses.

- The build uses the same pinned Python 3.12 slim Debian Bookworm base, Python,
  pip, and Cython versions described in the repository's
  [third-party notices](../../licenses/RELEASE-NOTICE.md). Debian copyright and
  license files remain in the image. The associated
  [Debian corresponding-source manifest](../../licenses/debian-corresponding-source.json)
  identifies the upstream source locations.
- This Enterprise runner additionally bundles the official Linux amd64
  kubectl v1.36.1 binary under the Apache License 2.0. See the
  [Kubernetes upstream source and license](https://github.com/kubernetes/kubernetes/tree/v1.36.1)
  and the [pinned dependency hashes](../release-gate/runtime/BUILD-DEPS.lock).
