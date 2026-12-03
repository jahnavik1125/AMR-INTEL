# Official WHO GLASS Laboratory Surveillance Exports

This directory holds **only** verified official **WHO GLASS laboratory isolate surveillance** datasets (`source_domain = "WHO_GLASS_LAB_SURVEILLANCE"`) containing real isolate denominators (`n_tested`, `n_resistant`).

It is **strictly separated** from WHO Global Health Observatory (GHO) SDG 3.d.2 indicator datasets (`data/raw/who_gho_sdg3d2/`).

## How to Import an Official WHO GLASS Export

1. Download the official surveillance CSV from the WHO GLASS Dashboard:
   https://worldhealthorg.shinyapps.io/glass-dashboard/
2. Run the strict validator & importer:
   ```powershell
   python data/scripts/import_glass_lab.py `
     --input "C:\path\to\official_who_glass_export.csv" `
     --dataset-name "WHO GLASS 2022 BSI AMR" `
     --publication-date "2022-12-09"
   ```
3. Re-run the integrity auditor:
   ```powershell
   python data/scripts/verify_datasets.py
   ```
