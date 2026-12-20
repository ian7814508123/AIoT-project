# Evaluation Report — `c22_aquaculture`

- **Calibration End:** `2026-08-10T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `15.0` | **Fair Baseline Threshold (z):** `15.0`
- **Seeds:** `20` (`0..19`) | **Test Span:** `48.92 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation Rate | Realized FP/week |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.725 [0.625, 0.825] | 10.08 [7.25, 12.92] | 0.921 | 25.81 |
| `borderline` | Fair 3σ Baseline | 0.263 [0.174, 0.351] | 7.57 [3.19, 11.94] | 0.000 | 1.52 |
| `clear` | Production Engine | 0.775 [0.675, 0.875] | 10.57 [7.95, 13.19] | 0.921 | 25.78 |
| `clear` | Fair 3σ Baseline | 0.275 [0.191, 0.359] | 5.84 [2.86, 8.83] | 0.000 | 1.68 |
