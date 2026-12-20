# Evaluation Report — `do22340_goat`

- **Calibration End:** `2026-07-29T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `5.6035` | **Fair Baseline Threshold (z):** `5.5887`
- **Seeds:** `20` (`0..19`) | **Test Span:** `14.62 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation Rate | Realized FP/week |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.863 [0.803, 0.922] | 9.06 [6.45, 11.67] | 0.404 | 0.79 |
| `borderline` | Fair 3σ Baseline | 0.537 [0.435, 0.640] | 5.50 [2.37, 8.64] | 0.000 | 0.00 |
| `clear` | Production Engine | 1.000 [1.000, 1.000] | 11.26 [10.29, 12.24] | 0.412 | 0.96 |
| `clear` | Fair 3σ Baseline | 0.800 [0.752, 0.848] | 14.27 [13.48, 15.05] | 0.000 | 0.12 |
