# Evaluation Report — `c22_aquaculture`

- **Calibration End:** `2026-08-10T23:00:00+08:00`
- **Alarm Budget:** `2.0 / week`
- **Production Threshold (z):** `15.0` **(SATURATED)** | **Fair Baseline Threshold (z):** `15.0` **(SATURATED)**
- **Clean Test Background (/week):** Prod Stage B `3.86` + Stage A `22.18` = `26.04` | Fair Baseline `1.43`
- **Seeds:** `20` (`0..19`) | **Test Span:** `48.92 days`

| Severity | Engine | Event Recall (95% CI) | Mean Delay h (95% CI) | Sensor Fault Isolation | Process Event Preservation | Stage B FP/wk | Stage A Bg/wk | Total Unmatched/wk |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `borderline` | Production Engine | 0.730 [0.637, 0.823] | 8.54 [5.87, 11.22] | 0.950 | 1.000 | 3.83 | 21.97 | 25.80 |
| `borderline` | Fair 3σ Baseline | 0.350 [0.245, 0.455] | 8.84 [5.92, 11.76] | N/A (不支援) | N/A (不支援) | 1.68 | 0.00 | 1.68 |
| `clear` | Production Engine | 0.750 [0.665, 0.835] | 8.56 [5.90, 11.22] | 0.950 | 1.000 | 3.82 | 21.98 | 25.80 |
| `clear` | Fair 3σ Baseline | 0.420 [0.340, 0.500] | 10.46 [6.90, 14.02] | N/A (不支援) | N/A (不支援) | 1.94 | 0.00 | 1.94 |
