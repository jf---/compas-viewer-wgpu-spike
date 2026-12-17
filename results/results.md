# Results

2026-12-17T10:30:07, macOS-15.3.2-arm64-arm-64bit-Mach-O, Python 3.13.14

compas 3.0.0, compas_viewer 3.0.0, pygfx 0.18.0, wgpu 0.33.0, PySide6 6.12.1, PyOpenGL 4.0.0, numpy 2.5.5

- Apple M1 Max, 4.1 Metal - 89.3, 2560×1600 px, MSAA 4x
- Apple M1 Max, Metal, 2560×1600 px, ddaa

Median of the process medians, with the lowest and highest process in brackets. Columns are object counts.

## Orbit, opaque

| ms | 100 | 1,000 | 10,000 |
|---|---:|---:|---:|
| compas_viewer 3.0 (OpenGL) | 1.61 (1.58–2.45) | 8.79 (8.41–9.00) | 67.09 (64.36–69.88) |
| OpenGL, Python settings loop removed | 1.15 (1.05–1.88) | 1.46 (1.44–2.84) | 4.13 (4.12–4.56) |
| pygfx, one object per box | 5.83 (5.23–6.40) | 30.12 (30.11–30.52) | 338.68 (332.66–352.65) |
| pygfx, batched | 2.44 (2.34–2.62) | 2.64 (2.52–3.61) | 2.34 (2.31–2.46) |

## Orbit, translucent

| ms | 100 | 1,000 | 10,000 |
|---|---:|---:|---:|
| compas_viewer 3.0 (OpenGL) | 7.65 (7.55–7.81) | 59.02 (58.90–59.85) | 580.71 (572.54–581.93) |
| OpenGL, Python settings loop removed | 6.97 (6.77–7.05) | 52.45 (52.42–53.47) | 512.81 (509.17–513.72) |
| pygfx, one object per box | 5.99 (5.39–6.01) | 29.21 (28.89–29.39) | 338.82 (338.29–341.80) |
| pygfx, batched | 2.34 (2.33–2.34) | 2.35 (2.31–2.37) | 2.61 (2.40–5.00) |

## Move one object + redraw

| ms | 100 | 1,000 | 10,000 |
|---|---:|---:|---:|
| compas_viewer 3.0 (OpenGL) | 1.57 (1.53–2.38) | 8.66 (8.41–8.93) | 67.91 (66.47–69.35) |
| OpenGL, Python settings loop removed | 1.16 (1.01–1.88) | 2.85 (1.42–2.90) | 4.18 (4.10–4.29) |
| pygfx, one object per box | 5.87 (5.67–5.99) | 29.78 (28.93–29.79) | 338.80 (327.69–339.44) |
| pygfx, batched | 2.58 (2.38–2.66) | 3.84 (3.82–3.91) | 2.47 (2.40–2.50) |

## Move all objects + redraw

| ms | 100 | 1,000 | 10,000 |
|---|---:|---:|---:|
| compas_viewer 3.0 (OpenGL) | 1.70 (1.62–2.59) | 9.81 (9.64–9.92) | 76.13 (74.59–77.47) |
| OpenGL, Python settings loop removed | 1.28 (1.11–2.00) | 2.49 (2.31–4.03) | 14.10 (13.87–17.37) |
| pygfx, one object per box | 13.29 (12.89–13.56) | 106.26 (104.26–108.91) | 1171.25 (1146.11–1174.38) |
| pygfx, batched | 2.51 (2.39–2.71) | 3.77 (3.73–4.06) | 4.27 (4.26–4.30) |

## Pick one pixel

| ms | 100 | 1,000 | 10,000 |
|---|---:|---:|---:|
| compas_viewer 3.0 (OpenGL) | 2.32 (2.14–2.43) | 8.33 (7.93–8.52) | 62.84 (61.66–64.21) |
| OpenGL, Python settings loop removed | 1.72 (1.55–1.89) | 2.06 (2.04–2.25) | 3.46 (3.07–6.28) |
| pygfx, one object per box | 1.47 (1.44–1.51) | 1.49 (1.47–1.54) | 1.51 (1.40–1.55) |
| pygfx, batched | 1.48 (1.42–1.50) | 1.67 (1.44–1.72) | 1.50 (1.46–1.52) |

## Orbit, opaque: CPU time before waiting for the GPU

| ms | 100 | 1,000 | 10,000 |
|---|---:|---:|---:|
| compas_viewer 3.0 (OpenGL) | 1.08 (1.05–1.24) | 6.48 (6.42–6.61) | 59.87 (56.10–60.45) |
| OpenGL, Python settings loop removed | 0.64 (0.53–0.66) | 0.63 (0.58–0.65) | 0.80 (0.79–0.86) |
| pygfx, one object per box | 3.20 (2.87–3.70) | 26.00 (25.82–26.49) | 252.82 (243.39–264.68) |
| pygfx, batched | 1.01 (0.98–1.19) | 1.12 (0.99–1.18) | 1.00 (0.93–1.09) |

## Scene setup

| s | 100 | 1,000 | 10,000 |
|---|---:|---:|---:|
| compas_viewer 3.0 (OpenGL) | 1.14 (1.08–1.28) | 2.82 (2.71–2.93) | 40.79 (40.68–40.85) |
| OpenGL, Python settings loop removed | 0.89 (0.89–0.92) | 2.69 (2.67–2.72) | 40.83 (40.59–42.68) |
| pygfx, one object per box | 1.38 (1.28–1.48) | 3.51 (3.49–3.58) | 27.16 (25.95–28.45) |
| pygfx, batched | 1.11 (1.09–1.15) | 1.20 (1.16–1.23) | 1.78 (1.77–1.94) |

## Peak memory

| MB | 100 | 1,000 | 10,000 |
|---|---:|---:|---:|
| compas_viewer 3.0 (OpenGL) | 213.11 (211.59–263.39) | 241.78 (240.11–300.56) | 619.55 (588.39–636.70) |
| OpenGL, Python settings loop removed | 213.30 (212.62–263.64) | 241.50 (237.30–291.81) | 624.72 (592.92–701.20) |
| pygfx, one object per box | 118.06 (116.75–164.94) | 249.41 (247.62–284.91) | 1498.59 (1478.61–1525.06) |
| pygfx, batched | 104.34 (104.17–150.05) | 110.17 (109.12–153.50) | 147.81 (146.28–179.11) |

## Picking returns the right object (opaque)

- compas_viewer 3.0 (OpenGL): 6/9, 9/9
- OpenGL, Python settings loop removed: 6/9, 9/9
- pygfx, one object per box: 9/9
- pygfx, batched: 9/9

