# GascadeTS development

This folder is the canonical working checkout for GascadeTS. Develop and test
the app here; Start_GascadeTS.cmd runs these source files directly.

The origin remote is https://github.com/Bleevoe/GascadeTS.git. Preserve the
existing upstream history and make local commits for completed changes.
Push completed commits to the user's GitHub fork as part of finishing the work,
and verify that the local branch matches GitHub. The user has authorized this
ongoing workflow. If command-line authentication is unavailable, publish through
the connected GitHub app and sync the checkout to the published history.

Run the regression suite from this directory:

```powershell
& 'C:\Program Files\LibreOffice\program\python.exe' -B -m unittest -v
```

Keep the live and demo launchers distinct, and preserve the synthetic demo.
Keep personal EE.log data and backup directories out of Git.
