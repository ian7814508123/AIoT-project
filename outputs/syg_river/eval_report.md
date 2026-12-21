# Evaluation Report — `syg_river`

- **Calibration End:** `2026-03-14T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `14.4756` | **Fair Baseline Threshold (z):** `14.4756`
- **Clean Test Background (/week):** Prod Stage B `5.65` + Stage A `6.25` = `11.90` | Fair Baseline `0.89`
- **Seeds:** `20` (`0..19`) | **Test Span:** `47.04 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation | Process Event Preservation | Stage B FP/wk | Stage A Bg/wk | Total Unmatched/wk |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.780 [0.684, 0.876] | 11.76 [8.59, 14.93] | 0.721 | 0.765 | 5.48 | 6.18 | 11.65 |
| `borderline` | Fair 3σ Baseline | 0.280 [0.192, 0.368] | 12.01 [4.86, 19.16] | N/A (不支援) | N/A (不支援) | 0.85 | 0.00 | 0.85 |
| `clear` | Production Engine | 0.850 [0.759, 0.941] | 12.23 [8.76, 15.70] | 0.754 | 0.765 | 5.46 | 6.17 | 11.63 |
| `clear` | Fair 3σ Baseline | 0.420 [0.320, 0.520] | 9.90 [5.02, 14.79] | N/A (不支援) | N/A (不支援) | 0.89 | 0.00 | 0.89 |
