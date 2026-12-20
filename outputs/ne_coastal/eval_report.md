# Evaluation Report — `ne_coastal`

- **Calibration End:** `2026-07-22T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `5.0587` | **Fair Baseline Threshold (z):** `5.1075`
- **Seeds:** `20` (`0..19`) | **Test Span:** `32.42 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation Rate | Realized FP/week |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.887 [0.828, 0.947] | 13.63 [10.60, 16.66] | 0.688 | 4.78 |
| `borderline` | Fair 3σ Baseline | 0.350 [0.240, 0.460] | 7.78 [3.64, 11.92] | 0.000 | 2.18 |
| `clear` | Production Engine | 0.950 [0.902, 0.998] | 12.18 [9.39, 14.97] | 0.617 | 4.78 |
| `clear` | Fair 3σ Baseline | 0.575 [0.498, 0.652] | 8.84 [5.51, 12.18] | 0.000 | 2.22 |
