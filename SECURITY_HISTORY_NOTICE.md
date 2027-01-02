# Sensitive-data history notice

HEAD on this branch removes live wallet, bank-routing, card, balance, and payout-routing values from tracked files and loads settlement destinations from environment variables.

Deleting or redacting a file on a branch does not remove the values from git history, forks, caches, or public clones. Those historical values must be treated as exposed.

Required follow-up, each needing separate owner approval:

1. Rotate every exposed credential, wallet operational secret, and payment identifier that appeared in history.
2. Rewrite history with `git-filter-repo` and force-push only after the owner authorizes the rewrite.
3. Ask GitHub Support to purge cached views if the repository was public while the values were present.

This notice does not itself rotate keys, rewrite history, or change repository visibility.
