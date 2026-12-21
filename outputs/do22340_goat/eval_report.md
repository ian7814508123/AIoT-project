# Evaluation Report — `do22340_goat`

- **Calibration End:** `2026-07-29T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `5.6035` | **Fair Baseline Threshold (z):** `5.5887`
- **Clean Test Background (/week):** Prod Stage B `0.96` + Stage A `0.00` = `0.96` | Fair Baseline `0.00`
- **Seeds:** `20` (`0..19`) | **Test Span:** `14.62 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation | Process Event Preservation | Stage B FP/wk | Stage A Bg/wk | Total Unmatched/wk |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.887 [0.830, 0.945] | 7.40 [5.34, 9.46] | 0.287 | 1.000 | 0.72 | 0.10 | 0.81 |
| `borderline` | Fair 3σ Baseline | 0.545 [0.465, 0.625] | 4.81 [2.45, 7.17] | N/A (不支援) | N/A (不支援) | 0.00 | 0.00 | 0.00 |
| `clear` | Production Engine | 1.000 [1.000, 1.000] | 8.29 [7.36, 9.23] | 0.350 | 1.000 | 0.84 | 0.24 | 1.08 |
| `clear` | Fair 3σ Baseline | 0.797 [0.767, 0.828] | 10.37 [8.97, 11.78] | N/A (不支援) | N/A (不支援) | 0.24 | 0.00 | 0.24 |
