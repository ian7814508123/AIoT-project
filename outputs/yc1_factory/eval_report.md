# Evaluation Report — `yc1_factory`

- **Calibration End:** `2026-07-26T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `6.2879` | **Fair Baseline Threshold (z):** `6.2688`
- **Clean Test Background (/week):** Prod Stage B `3.11` + Stage A `0.97` = `4.08` | Fair Baseline `0.78`
- **Seeds:** `20` (`0..19`) | **Test Span:** `36.0 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation | Process Event Preservation | Stage B FP/wk | Stage A Bg/wk | Total Unmatched/wk |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.810 [0.727, 0.893] | 7.79 [5.71, 9.88] | 0.733 | 1.000 | 3.01 | 0.98 | 4.00 |
| `borderline` | Fair 3σ Baseline | 0.380 [0.289, 0.471] | 4.61 [2.50, 6.73] | N/A (不支援) | N/A (不支援) | 0.71 | 0.00 | 0.71 |
| `clear` | Production Engine | 0.910 [0.846, 0.974] | 6.76 [5.25, 8.27] | 0.704 | 1.000 | 2.97 | 0.98 | 3.95 |
| `clear` | Fair 3σ Baseline | 0.670 [0.607, 0.733] | 6.40 [4.35, 8.46] | N/A (不支援) | N/A (不支援) | 0.76 | 0.00 | 0.76 |
