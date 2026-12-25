# ADR-255: five holes the security and resilience audit found, and how each is closed

**Date:** 2026-12-25 · **Status:** accepted (operator chose "Fix all five")

- **Context:** each hole was first reproduced on a scratch copy. (1) The local app answered any web page open in the operator's browser. (2) A damaged file or a full disk could leave live positions open after 15:10. (3) Code written by a model was tested with the broker keys in its environment. (4) Order journals, paper books and the Mac's own commits had no backup. (5) Some libraries had known flaws.
- **Options:** for (1), a login on the local app, or a check of where each request comes from. For (2), a second copy of every file, or rebuilding from the order journal. For (3), a container, or a bare environment with macOS's own sandbox. For (4), push to GitHub, or the private bucket already paid for.
- **Choice:** the second option each time.
  1. `api/origin.py` refuses a request that names another host or comes from another site.
  2. The order journal is the record of last resort: `open.json` is rebuilt from it, and a lost `deploy.json` closes the book. The kill switch trips before it logs. A 16 MB reserve is freed when the disk fills. No session is armed or entered with under 1 GB free, or without the dead-man switch running. Refused logins wait 30 s to 5 minutes.
  3. `devtools/fixer.py` gives checks a short list of variables, refuses new code that reaches for the system, the network or a key, and uses `sandbox-exec` on a Mac.
  4. `make agents-backup` also sends orders, books and a bundle of unpushed commits to the bucket, never to GitHub: the repository is public. `make daily-run` ends with it. `make health` is red under 5 GB free or 48 hours without a backup.
  5. Libraries updated, except the three in S-083.
- **Why:** no new service, no cost, and nothing for the operator to remember.
- **Cost if wrong:** a name the app should answer to is refused until it is added to `EULERLAB_ALLOWED_HOSTS`; a good agent fix may be refused and has to be made by hand.
