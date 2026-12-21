# Evaluation Report — `cb13505_construction`

- **Calibration End:** `2026-02-25T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `4.7065` | **Fair Baseline Threshold (z):** `4.7058`
- **Clean Test Background (/week):** Prod Stage B `4.08` + Stage A `0.19` = `4.27` | Fair Baseline `1.11`
- **Seeds:** `20` (`0..19`) | **Test Span:** `37.71 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation | Process Event Preservation | Stage B FP/wk | Stage A Bg/wk | Total Unmatched/wk |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.830 [0.760, 0.900] | 7.95 [5.91, 10.00] | 0.546 | 1.000 | 3.73 | 0.21 | 3.94 |
| `borderline` | Fair 3σ Baseline | 0.480 [0.409, 0.551] | 5.27 [2.54, 8.00] | N/A (不支援) | N/A (不支援) | 1.04 | 0.00 | 1.04 |
| `clear` | Production Engine | 0.930 [0.884, 0.976] | 8.29 [6.96, 9.61] | 0.650 | 1.000 | 3.75 | 0.25 | 4.00 |
| `clear` | Fair 3σ Baseline | 0.710 [0.653, 0.767] | 12.43 [10.63, 14.23] | N/A (不支援) | N/A (不支援) | 1.10 | 0.00 | 1.10 |
