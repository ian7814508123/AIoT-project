# Evaluation Report — `ne_coastal`

- **Calibration End:** `2026-07-22T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `5.0587` | **Fair Baseline Threshold (z):** `5.1075`
- **Clean Test Background (/week):** Prod Stage B `1.73` + Stage A `3.02` = `4.75` | Fair Baseline `2.16`
- **Seeds:** `20` (`0..19`) | **Test Span:** `32.42 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation | Process Event Preservation | Stage B FP/wk | Stage A Bg/wk | Total Unmatched/wk |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.850 [0.790, 0.910] | 12.61 [9.47, 15.76] | 0.675 | 0.800 | 1.74 | 2.98 | 4.72 |
| `borderline` | Fair 3σ Baseline | 0.420 [0.346, 0.494] | 4.43 [2.19, 6.67] | N/A (不支援) | N/A (不支援) | 2.15 | 0.00 | 2.15 |
| `clear` | Production Engine | 0.940 [0.886, 0.994] | 12.87 [10.35, 15.39] | 0.554 | 0.850 | 1.75 | 3.00 | 4.75 |
| `clear` | Fair 3σ Baseline | 0.610 [0.553, 0.667] | 5.15 [2.89, 7.41] | N/A (不支援) | N/A (不支援) | 2.22 | 0.00 | 2.22 |
