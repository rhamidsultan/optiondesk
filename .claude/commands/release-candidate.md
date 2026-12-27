Cut the Friday release candidate.

1. Check `main` is green and every merged PBI of the sprint is Done except for staging. Every
   pull request since the last version that changed a screen has a `ui-reviewer` PASS; if one has not, run it first.
2. Work out the version (MINOR for the sprint, PATCH for fixes) and the next `-rc.N`.
3. Tell the owner the exact command to tag (`git tag vX.Y.0-rc.N <commit> && git push origin vX.Y.0-rc.N`), or tag it if
   the owner has said to; the release workflow builds the image.
4. After staging deploys it, collect the smoke and replay reports into the "Sprint N" issue for Saturday's review.
