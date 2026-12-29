# GascadeTS development

This folder is the canonical working checkout for GascadeTS. Develop and test
the app here; Start_GascadeTS.cmd runs these source files directly.

The origin remote is https://github.com/Bleevoe/GascadeTS.git. Preserve the
existing upstream history and make local commits for completed changes.

Run the regression suite from this directory:

```powershell
& 'C:\Program Files\LibreOffice\program\python.exe' -B -m unittest -v
```

Keep the live and demo launchers distinct, and preserve the synthetic demo.
Keep personal EE.log data and backup directories out of Git.
