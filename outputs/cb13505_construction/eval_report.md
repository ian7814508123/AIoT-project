# Evaluation Report — `cb13505_construction`

- **Calibration End:** `2026-02-25T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `4.7065` | **Fair Baseline Threshold (z):** `4.7058`
- **Seeds:** `20` (`0..19`) | **Test Span:** `37.71 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation Rate | Realized FP/week |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.863 [0.782, 0.943] | 8.65 [6.78, 10.52] | 0.579 | 4.16 |
| `borderline` | Fair 3σ Baseline | 0.500 [0.400, 0.600] | 4.58 [2.27, 6.88] | 0.000 | 1.05 |
| `clear` | Production Engine | 0.963 [0.920, 1.005] | 11.10 [9.97, 12.22] | 0.621 | 4.28 |
| `clear` | Fair 3σ Baseline | 0.738 [0.691, 0.784] | 15.12 [13.59, 16.65] | 0.000 | 1.09 |
