# Evaluation Report — `syg_river`

- **Calibration End:** `2026-03-14T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `14.4756` | **Fair Baseline Threshold (z):** `14.4756`
- **Seeds:** `20` (`0..19`) | **Test Span:** `47.04 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation Rate | Realized FP/week |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.662 [0.553, 0.772] | 8.45 [5.88, 11.02] | 0.746 | 11.84 |
| `borderline` | Fair 3σ Baseline | 0.163 [0.094, 0.231] | 6.17 [0.15, 12.18] | 0.000 | 0.91 |
| `clear` | Production Engine | 0.800 [0.719, 0.881] | 10.68 [7.25, 14.10] | 0.658 | 11.75 |
| `clear` | Fair 3σ Baseline | 0.388 [0.307, 0.468] | 10.26 [3.21, 17.32] | 0.000 | 0.92 |
