# Evaluation Report — `yc1_factory`

- **Calibration End:** `2026-07-26T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `6.2879` | **Fair Baseline Threshold (z):** `6.2688`
- **Seeds:** `20` (`0..19`) | **Test Span:** `36.0 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation Rate | Realized FP/week |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.725 [0.641, 0.809] | 7.88 [5.48, 10.29] | 0.779 | 3.91 |
| `borderline` | Fair 3σ Baseline | 0.250 [0.174, 0.326] | 2.00 [2.00, 2.00] | 0.000 | 0.70 |
| `clear` | Production Engine | 0.887 [0.817, 0.958] | 7.70 [5.88, 9.53] | 0.667 | 3.91 |
| `clear` | Fair 3σ Baseline | 0.550 [0.478, 0.622] | 5.75 [3.00, 8.50] | 0.000 | 0.70 |
