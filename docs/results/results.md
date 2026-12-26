# Results

Written by `python -m models.run_results`. Averages and counts only. The same tables are in `results.json`.

Backtest and live predictions are reported apart. A backtest row was predicted by a model trained only on earlier games; a live row was saved before tip-off.

The sportsbook line is a snapshot from up to a few hours before tip-off, not the closing line. Lines are saved for game markets and player points only.

## What was scored

Players:

| prediction_mode | games | predictions | first_date | last_date |
|---|---|---|---|---|
| backtest | 4,298 | 7,360,160 | 2023-11-09 | 2026-12-23 |
| live | 20 | 33,004 | 2026-12-21 | 2026-12-23 |

Teams:

| prediction_mode | games | predictions | first_date | last_date |
|---|---|---|---|---|
| backtest | 4,127 | 45,397 | 2023-12-04 | 2026-12-25 |
| live | 24 | 249 | 2026-12-21 | 2026-12-25 |

## Backtest

![player error, backtest](player_error_backtest.png)

![points against line, backtest](points_against_line_backtest.png)

![points by minutes, backtest](points_by_minutes_backtest.png)

![win probability calibration, backtest](win_probability_calibration_backtest.png)

### Player markets against the baseline

| market_key | model | predictions | mae | baseline_mae | difference_pct |
|---|---|---|---|---|---|
| player_assists | baseline_last10 | 92,002 | 1.364 | 1.364 | 0.000 |
| player_assists | baseline_median10 | 92,002 | 1.355 | 1.364 | -0.658 |
| player_assists | blend | 92,002 | 1.281 | 1.364 | -6.068 |
| player_assists | blend_mean | 92,002 | 1.323 | 1.364 | -3.013 |
| player_assists | boosting | 92,002 | 1.298 | 1.364 | -4.796 |
| player_assists | boosting_mean | 92,002 | 1.329 | 1.364 | -2.588 |
| player_assists | poisson_median | 92,002 | 1.280 | 1.364 | -6.121 |
| player_assists | ridge | 92,002 | 1.323 | 1.364 | -3.006 |
| player_blocks | baseline_last10 | 92,002 | 0.516 | 0.516 | 0.000 |
| player_blocks | baseline_median10 | 92,002 | 0.442 | 0.516 | -14.345 |
| player_blocks | blend | 92,002 | 0.419 | 0.516 | -18.744 |
| player_blocks | blend_mean | 92,002 | 0.524 | 0.516 | 1.465 |
| player_blocks | boosting | 92,002 | 0.460 | 0.516 | -10.789 |
| player_blocks | boosting_mean | 92,002 | 0.529 | 0.516 | 2.532 |
| player_blocks | poisson_median | 92,002 | 0.418 | 0.516 | -19.021 |
| player_blocks | ridge | 92,002 | 0.527 | 0.516 | 2.150 |
| player_fantasy_draftkings | baseline_last10 | 92,002 | 7.868 | 7.868 | 0.000 |
| player_fantasy_draftkings | blend_mean | 92,002 | 7.491 | 7.868 | -4.791 |
| player_fantasy_draftkings | boosting_mean | 92,002 | 7.512 | 7.868 | -4.521 |
| player_fantasy_draftkings | ridge | 92,002 | 7.507 | 7.868 | -4.581 |
| player_fantasy_fanduel | baseline_last10 | 92,002 | 7.903 | 7.903 | 0.000 |
| player_fantasy_fanduel | blend_mean | 92,002 | 7.523 | 7.903 | -4.807 |
| player_fantasy_fanduel | boosting_mean | 92,002 | 7.550 | 7.903 | -4.473 |
| player_fantasy_fanduel | ridge | 92,002 | 7.538 | 7.903 | -4.627 |
| player_points | baseline_last10 | 92,002 | 4.670 | 4.670 | 0.000 |
| player_points | baseline_median10 | 92,002 | 4.720 | 4.670 | 1.065 |
| player_points | blend | 92,002 | 4.439 | 4.670 | -4.952 |
| player_points | blend_mean | 92,002 | 4.479 | 4.670 | -4.107 |
| player_points | boosting | 92,002 | 4.443 | 4.670 | -4.874 |
| player_points | boosting_mean | 92,002 | 4.501 | 4.670 | -3.627 |
| player_points | poisson_median | 92,002 | 4.466 | 4.670 | -4.382 |
| player_points | ridge | 92,002 | 4.491 | 4.670 | -3.837 |
| player_points_assists | baseline_last10 | 92,002 | 5.158 | 5.158 | 0.000 |
| player_points_assists | blend_mean | 92,002 | 4.920 | 5.158 | -4.621 |
| player_points_assists | boosting_mean | 92,002 | 4.942 | 5.158 | -4.197 |
| player_points_assists | ridge | 92,002 | 4.932 | 5.158 | -4.393 |
| player_points_rebounds | baseline_last10 | 92,002 | 5.660 | 5.660 | 0.000 |
| player_points_rebounds | blend_mean | 92,002 | 5.403 | 5.660 | -4.537 |
| player_points_rebounds | boosting_mean | 92,002 | 5.423 | 5.660 | -4.185 |
| player_points_rebounds | ridge | 92,002 | 5.420 | 5.660 | -4.229 |
| player_points_rebounds_assists | baseline_last10 | 92,002 | 6.177 | 6.177 | 0.000 |
| player_points_rebounds_assists | blend_mean | 92,002 | 5.872 | 6.177 | -4.941 |
| player_points_rebounds_assists | boosting_mean | 92,002 | 5.892 | 6.177 | -4.616 |
| player_points_rebounds_assists | ridge | 92,002 | 5.887 | 6.177 | -4.690 |
| player_rebounds | baseline_last10 | 92,002 | 1.934 | 1.934 | 0.000 |
| player_rebounds | baseline_median10 | 92,002 | 1.946 | 1.934 | 0.623 |
| player_rebounds | blend | 92,002 | 1.836 | 1.934 | -5.083 |
| player_rebounds | blend_mean | 92,002 | 1.868 | 1.934 | -3.444 |
| player_rebounds | boosting | 92,002 | 1.847 | 1.934 | -4.516 |
| player_rebounds | boosting_mean | 92,002 | 1.872 | 1.934 | -3.234 |
| player_rebounds | poisson_median | 92,002 | 1.835 | 1.934 | -5.124 |
| player_rebounds | ridge | 92,002 | 1.875 | 1.934 | -3.045 |
| player_rebounds_assists | baseline_last10 | 92,002 | 2.672 | 2.672 | 0.000 |
| player_rebounds_assists | blend_mean | 92,002 | 2.561 | 2.672 | -4.150 |
| player_rebounds_assists | boosting_mean | 92,002 | 2.568 | 2.672 | -3.906 |
| player_rebounds_assists | ridge | 92,002 | 2.567 | 2.672 | -3.924 |
| player_steals | baseline_last10 | 92,002 | 0.717 | 0.717 | 0.000 |
| player_steals | baseline_median10 | 92,002 | 0.675 | 0.717 | -5.780 |
| player_steals | blend | 92,002 | 0.637 | 0.717 | -11.160 |
| player_steals | blend_mean | 92,002 | 0.703 | 0.717 | -1.909 |
| player_steals | boosting | 92,002 | 0.748 | 0.717 | 4.351 |
| player_steals | boosting_mean | 92,002 | 0.705 | 0.717 | -1.678 |
| player_steals | poisson_median | 92,002 | 0.636 | 0.717 | -11.242 |
| player_steals | ridge | 92,002 | 0.702 | 0.717 | -2.087 |
| player_threes | baseline_last10 | 92,002 | 0.894 | 0.894 | 0.000 |
| player_threes | baseline_median10 | 92,002 | 0.868 | 0.894 | -2.888 |
| player_threes | blend | 92,002 | 0.823 | 0.894 | -7.973 |
| player_threes | blend_mean | 92,002 | 0.881 | 0.894 | -1.417 |
| player_threes | boosting | 92,002 | 0.837 | 0.894 | -6.332 |
| player_threes | boosting_mean | 92,002 | 0.884 | 0.894 | -1.125 |
| player_threes | poisson_median | 92,002 | 0.822 | 0.894 | -8.057 |
| player_threes | ridge | 92,002 | 0.882 | 0.894 | -1.289 |
| player_turnovers | baseline_last10 | 92,002 | 0.903 | 0.903 | 0.000 |
| player_turnovers | baseline_median10 | 92,002 | 0.878 | 0.903 | -2.751 |
| player_turnovers | blend | 92,002 | 0.819 | 0.903 | -9.286 |
| player_turnovers | blend_mean | 92,002 | 0.871 | 0.903 | -3.591 |
| player_turnovers | boosting | 92,002 | 0.841 | 0.903 | -6.855 |
| player_turnovers | boosting_mean | 92,002 | 0.877 | 0.903 | -2.953 |
| player_turnovers | poisson_median | 92,002 | 0.819 | 0.903 | -9.360 |
| player_turnovers | ridge | 92,002 | 0.870 | 0.903 | -3.681 |

### Player markets against the line

| market_key | model | predictions | mae | line_mae | baseline_mae | sides_taken | side_hit_rate |
|---|---|---|---|---|---|---|---|
| player_points | baseline_last10 | 484 | 5.141 | 4.842 | 5.141 | 475 | 0.484 |
| player_points | baseline_median10 | 484 | 5.204 | 4.842 | 5.141 | 450 | 0.487 |
| player_points | blend | 484 | 4.917 | 4.842 | 5.141 | 483 | 0.524 |
| player_points | blend_mean | 484 | 4.918 | 4.842 | 5.141 | 483 | 0.524 |
| player_points | boosting | 484 | 4.921 | 4.842 | 5.141 | 483 | 0.518 |
| player_points | boosting_mean | 484 | 4.919 | 4.842 | 5.141 | 483 | 0.532 |
| player_points | poisson_median | 484 | 4.905 | 4.842 | 5.141 | 471 | 0.531 |
| player_points | ridge | 484 | 4.933 | 4.842 | 5.141 | 483 | 0.516 |

### Points by minutes group

| minutes_group | model | predictions | mae | baseline_mae |
|---|---|---|---|---|
| under 15 | baseline_last10 | 22,021 | 3.259 | 3.259 |
| under 15 | baseline_median10 | 22,021 | 3.298 | 3.259 |
| under 15 | blend | 22,021 | 3.047 | 3.259 |
| under 15 | blend_mean | 22,021 | 3.134 | 3.259 |
| under 15 | boosting | 22,021 | 3.040 | 3.259 |
| under 15 | boosting_mean | 22,021 | 3.172 | 3.259 |
| under 15 | poisson_median | 22,021 | 3.103 | 3.259 |
| under 15 | ridge | 22,021 | 3.155 | 3.259 |
| 15 to 25 | baseline_last10 | 29,308 | 4.417 | 4.417 |
| 15 to 25 | baseline_median10 | 29,308 | 4.447 | 4.417 |
| 15 to 25 | blend | 29,308 | 4.155 | 4.417 |
| 15 to 25 | blend_mean | 29,308 | 4.208 | 4.417 |
| 15 to 25 | boosting | 29,308 | 4.152 | 4.417 |
| 15 to 25 | boosting_mean | 29,308 | 4.210 | 4.417 |
| 15 to 25 | poisson_median | 29,308 | 4.172 | 4.417 |
| 15 to 25 | ridge | 29,308 | 4.224 | 4.417 |
| 25 to 32 | baseline_last10 | 23,922 | 5.248 | 5.248 |
| 25 to 32 | baseline_median10 | 23,922 | 5.333 | 5.248 |
| 25 to 32 | blend | 23,922 | 5.040 | 5.248 |
| 25 to 32 | blend_mean | 23,922 | 5.049 | 5.248 |
| 25 to 32 | boosting | 23,922 | 5.049 | 5.248 |
| 25 to 32 | boosting_mean | 23,922 | 5.071 | 5.248 |
| 25 to 32 | poisson_median | 23,922 | 5.052 | 5.248 |
| 25 to 32 | ridge | 23,922 | 5.053 | 5.248 |
| 32 and up | baseline_last10 | 16,751 | 6.144 | 6.144 |
| 32 and up | baseline_median10 | 16,751 | 6.193 | 6.144 |
| 32 and up | blend | 16,751 | 5.907 | 6.144 |
| 32 and up | blend_mean | 16,751 | 5.906 | 6.144 |
| 32 and up | boosting | 16,751 | 5.930 | 6.144 |
| 32 and up | boosting_mean | 16,751 | 5.943 | 6.144 |
| 32 and up | poisson_median | 16,751 | 5.934 | 6.144 |
| 32 and up | ridge | 16,751 | 5.914 | 6.144 |

### Game total and margin against the baseline

| market_key | model | predictions | mae | baseline_mae | difference_pct |
|---|---|---|---|---|---|
| spreads | baseline_last10 | 4,127 | 11.779 | 11.779 | 0.000 |
| spreads | blend | 4,127 | 11.266 | 11.779 | -4.357 |
| spreads | boosting_mean | 4,127 | 11.514 | 11.779 | -2.248 |
| spreads | ridge | 4,127 | 11.251 | 11.779 | -4.480 |
| totals | baseline_last10 | 4,127 | 15.844 | 15.844 | 0.000 |
| totals | blend | 4,127 | 15.027 | 15.844 | -5.152 |
| totals | boosting_mean | 4,127 | 15.264 | 15.844 | -3.659 |
| totals | ridge | 4,127 | 15.032 | 15.844 | -5.124 |

### Game total and margin against the line

| market_key | model | predictions | mae | line_mae | baseline_mae | sides_taken | side_hit_rate | exchange_games | exchange_mae |
|---|---|---|---|---|---|---|---|---|---|
| spreads | baseline_last10 | 40 | 13.166 | 13.412 | 13.166 | 39 | 0.590 | 0 |  |
| spreads | blend | 40 | 13.543 | 13.412 | 13.166 | 40 | 0.550 | 0 |  |
| spreads | boosting_mean | 40 | 13.791 | 13.412 | 13.166 | 40 | 0.550 | 0 |  |
| spreads | ridge | 40 | 13.582 | 13.412 | 13.166 | 40 | 0.525 | 0 |  |
| totals | baseline_last10 | 40 | 15.567 | 15.550 | 15.567 | 39 | 0.487 | 0 |  |
| totals | blend | 40 | 15.452 | 15.550 | 15.568 | 40 | 0.575 | 0 |  |
| totals | boosting_mean | 40 | 15.142 | 15.550 | 15.568 | 40 | 0.575 | 0 |  |
| totals | ridge | 40 | 15.811 | 15.550 | 15.568 | 40 | 0.475 | 0 |  |

### Home win probability

| games_covered | source | games | brier | log_loss |
|---|---|---|---|---|
| all | baseline_last10 | 4,127 | 0.226 | 0.641 |
| all | blend | 4,127 | 0.210 | 0.607 |
| all | logistic | 4,127 | 0.210 | 0.607 |
| games with a moneyline | baseline_last10 | 40 | 0.220 | 0.630 |
| games with a moneyline | blend | 40 | 0.226 | 0.642 |
| games with a moneyline | logistic | 40 | 0.227 | 0.646 |
| games with a moneyline | sportsbooks | 40 | 0.211 | 0.608 |
| games with a moneyline | prediction_markets | 31 | 0.214 | 0.614 |

## Live

![player error, live](player_error_live.png)

![points against line, live](points_against_line_live.png)

![points by minutes, live](points_by_minutes_live.png)

![win probability calibration, live](win_probability_calibration_live.png)

### Player markets against the baseline

| market_key | model | predictions | mae | baseline_mae | difference_pct |
|---|---|---|---|---|---|
| player_assists | baseline_last10 | 449 | 1.319 | 1.337 | -1.409 |
| player_assists | baseline_median10 | 449 | 1.336 | 1.337 | -0.081 |
| player_assists | blend | 341 | 1.246 | 1.305 | -4.476 |
| player_assists | blend_mean | 341 | 1.252 | 1.305 | -4.027 |
| player_assists | boosting | 449 | 1.295 | 1.337 | -3.156 |
| player_assists | boosting_mean | 449 | 1.303 | 1.337 | -2.562 |
| player_assists | poisson_median | 341 | 1.246 | 1.305 | -4.476 |
| player_assists | ridge | 449 | 1.293 | 1.337 | -3.320 |
| player_blocks | baseline_last10 | 449 | 0.442 | 0.442 | -0.041 |
| player_blocks | baseline_median10 | 449 | 0.345 | 0.442 | -21.947 |
| player_blocks | blend | 341 | 0.320 | 0.448 | -28.600 |
| player_blocks | blend_mean | 341 | 0.449 | 0.448 | 0.248 |
| player_blocks | boosting | 449 | 0.403 | 0.442 | -8.854 |
| player_blocks | boosting_mean | 449 | 0.460 | 0.442 | 4.052 |
| player_blocks | poisson_median | 341 | 0.320 | 0.448 | -28.600 |
| player_blocks | ridge | 449 | 0.452 | 0.442 | 2.299 |
| player_fantasy_draftkings | baseline_last10 | 449 | 7.569 | 7.647 | -1.013 |
| player_fantasy_draftkings | blend_mean | 341 | 7.574 | 7.878 | -3.868 |
| player_fantasy_draftkings | boosting_mean | 449 | 7.382 | 7.647 | -3.459 |
| player_fantasy_draftkings | ridge | 449 | 7.373 | 7.647 | -3.573 |
| player_fantasy_fanduel | baseline_last10 | 449 | 7.588 | 7.664 | -1.000 |
| player_fantasy_fanduel | blend_mean | 341 | 7.642 | 7.933 | -3.663 |
| player_fantasy_fanduel | boosting_mean | 449 | 7.423 | 7.664 | -3.149 |
| player_fantasy_fanduel | ridge | 449 | 7.395 | 7.664 | -3.518 |
| player_points | baseline_last10 | 449 | 4.467 | 4.469 | -0.047 |
| player_points | baseline_median10 | 449 | 4.433 | 4.469 | -0.802 |
| player_points | blend | 341 | 4.358 | 4.457 | -2.218 |
| player_points | blend_mean | 341 | 4.387 | 4.457 | -1.577 |
| player_points | boosting | 449 | 4.412 | 4.469 | -1.274 |
| player_points | boosting_mean | 449 | 4.434 | 4.469 | -0.782 |
| player_points | poisson_median | 341 | 4.364 | 4.457 | -2.095 |
| player_points | ridge | 449 | 4.419 | 4.469 | -1.111 |
| player_points_assists | baseline_last10 | 449 | 4.937 | 4.972 | -0.708 |
| player_points_assists | blend_mean | 341 | 4.814 | 4.951 | -2.774 |
| player_points_assists | boosting_mean | 449 | 4.860 | 4.972 | -2.251 |
| player_points_assists | ridge | 449 | 4.861 | 4.972 | -2.246 |
| player_points_rebounds | baseline_last10 | 449 | 5.401 | 5.441 | -0.745 |
| player_points_rebounds | blend_mean | 341 | 5.383 | 5.514 | -2.381 |
| player_points_rebounds | boosting_mean | 449 | 5.339 | 5.441 | -1.881 |
| player_points_rebounds | ridge | 449 | 5.329 | 5.441 | -2.070 |
| player_points_rebounds_assists | baseline_last10 | 449 | 5.927 | 5.987 | -1.007 |
| player_points_rebounds_assists | blend_mean | 341 | 5.897 | 6.089 | -3.153 |
| player_points_rebounds_assists | boosting_mean | 449 | 5.805 | 5.987 | -3.044 |
| player_points_rebounds_assists | ridge | 449 | 5.803 | 5.987 | -3.074 |
| player_rebounds | baseline_last10 | 449 | 1.895 | 1.911 | -0.859 |
| player_rebounds | baseline_median10 | 449 | 1.878 | 1.911 | -1.775 |
| player_rebounds | blend | 341 | 1.828 | 1.952 | -6.352 |
| player_rebounds | blend_mean | 341 | 1.866 | 1.952 | -4.390 |
| player_rebounds | boosting | 449 | 1.791 | 1.911 | -6.278 |
| player_rebounds | boosting_mean | 449 | 1.818 | 1.911 | -4.909 |
| player_rebounds | poisson_median | 341 | 1.821 | 1.952 | -6.683 |
| player_rebounds | ridge | 449 | 1.820 | 1.911 | -4.801 |
| player_rebounds_assists | baseline_last10 | 449 | 2.534 | 2.570 | -1.398 |
| player_rebounds_assists | blend_mean | 341 | 2.473 | 2.614 | -5.389 |
| player_rebounds_assists | boosting_mean | 449 | 2.432 | 2.570 | -5.385 |
| player_rebounds_assists | ridge | 449 | 2.423 | 2.570 | -5.710 |
| player_steals | baseline_last10 | 449 | 0.698 | 0.703 | -0.684 |
| player_steals | baseline_median10 | 449 | 0.651 | 0.703 | -7.279 |
| player_steals | blend | 341 | 0.616 | 0.707 | -12.877 |
| player_steals | blend_mean | 341 | 0.699 | 0.707 | -1.133 |
| player_steals | boosting | 449 | 0.710 | 0.703 | 1.122 |
| player_steals | boosting_mean | 449 | 0.698 | 0.703 | -0.607 |
| player_steals | poisson_median | 341 | 0.616 | 0.707 | -12.877 |
| player_steals | ridge | 449 | 0.690 | 0.703 | -1.777 |
| player_threes | baseline_last10 | 449 | 0.866 | 0.866 | -0.058 |
| player_threes | baseline_median10 | 449 | 0.844 | 0.866 | -2.570 |
| player_threes | blend | 341 | 0.821 | 0.871 | -5.739 |
| player_threes | blend_mean | 341 | 0.872 | 0.871 | 0.100 |
| player_threes | boosting | 449 | 0.845 | 0.866 | -2.440 |
| player_threes | boosting_mean | 449 | 0.884 | 0.866 | 1.985 |
| player_threes | poisson_median | 341 | 0.821 | 0.871 | -5.739 |
| player_threes | ridge | 449 | 0.872 | 0.866 | 0.634 |
| player_turnovers | baseline_last10 | 449 | 0.932 | 0.938 | -0.564 |
| player_turnovers | baseline_median10 | 449 | 0.896 | 0.938 | -4.397 |
| player_turnovers | blend | 341 | 0.830 | 0.913 | -9.086 |
| player_turnovers | blend_mean | 341 | 0.857 | 0.913 | -6.143 |
| player_turnovers | boosting | 449 | 0.844 | 0.938 | -10.025 |
| player_turnovers | boosting_mean | 449 | 0.883 | 0.938 | -5.810 |
| player_turnovers | poisson_median | 341 | 0.830 | 0.913 | -9.086 |
| player_turnovers | ridge | 449 | 0.878 | 0.938 | -6.328 |

### Player markets against the line

| market_key | model | predictions | mae | line_mae | baseline_mae | sides_taken | side_hit_rate |
|---|---|---|---|---|---|---|---|
| player_points | baseline_last10 | 268 | 5.175 | 5.091 | 5.179 | 262 | 0.538 |
| player_points | baseline_median10 | 268 | 5.129 | 5.091 | 5.179 | 251 | 0.538 |
| player_points | blend | 201 | 5.024 | 5.067 | 5.176 | 201 | 0.517 |
| player_points | blend_mean | 201 | 5.043 | 5.067 | 5.176 | 201 | 0.557 |
| player_points | boosting | 268 | 5.094 | 5.091 | 5.179 | 267 | 0.532 |
| player_points | boosting_mean | 268 | 5.095 | 5.091 | 5.179 | 267 | 0.528 |
| player_points | poisson_median | 201 | 4.970 | 5.067 | 5.176 | 200 | 0.565 |
| player_points | ridge | 268 | 5.060 | 5.091 | 5.179 | 267 | 0.562 |

### Points by minutes group

| minutes_group | model | predictions | mae | baseline_mae |
|---|---|---|---|---|
| under 15 | baseline_last10 | 126 | 3.110 | 3.087 |
| under 15 | baseline_median10 | 126 | 3.198 | 3.087 |
| under 15 | blend | 96 | 3.094 | 3.008 |
| under 15 | blend_mean | 96 | 3.090 | 3.008 |
| under 15 | boosting | 126 | 3.175 | 3.087 |
| under 15 | boosting_mean | 126 | 3.211 | 3.087 |
| under 15 | poisson_median | 96 | 3.135 | 3.008 |
| under 15 | ridge | 126 | 3.231 | 3.087 |
| 15 to 25 | baseline_last10 | 143 | 4.206 | 4.231 |
| 15 to 25 | baseline_median10 | 143 | 4.140 | 4.231 |
| 15 to 25 | blend | 107 | 4.170 | 4.345 |
| 15 to 25 | blend_mean | 107 | 4.245 | 4.345 |
| 15 to 25 | boosting | 143 | 4.085 | 4.231 |
| 15 to 25 | boosting_mean | 143 | 4.145 | 4.231 |
| 15 to 25 | poisson_median | 107 | 4.187 | 4.345 |
| 15 to 25 | ridge | 143 | 4.176 | 4.231 |
| 25 to 32 | baseline_last10 | 112 | 5.073 | 5.075 |
| 25 to 32 | baseline_median10 | 112 | 4.982 | 5.075 |
| 25 to 32 | blend | 86 | 4.985 | 5.253 |
| 25 to 32 | blend_mean | 86 | 4.954 | 5.253 |
| 25 to 32 | boosting | 112 | 4.878 | 5.075 |
| 25 to 32 | boosting_mean | 112 | 4.786 | 5.075 |
| 25 to 32 | poisson_median | 86 | 4.802 | 5.253 |
| 25 to 32 | ridge | 112 | 4.834 | 5.075 |
| 32 and up | baseline_last10 | 68 | 6.531 | 6.531 |
| 32 and up | baseline_median10 | 68 | 6.434 | 6.531 |
| 32 and up | blend | 52 | 6.041 | 6.046 |
| 32 and up | blend_mean | 52 | 6.134 | 6.046 |
| 32 and up | boosting | 68 | 6.624 | 6.531 |
| 32 and up | boosting_mean | 68 | 6.727 | 6.531 |
| 32 and up | poisson_median | 52 | 6.269 | 6.046 |
| 32 and up | ridge | 68 | 6.451 | 6.531 |

### Game total and margin against the baseline

| market_key | model | predictions | mae | baseline_mae | difference_pct |
|---|---|---|---|---|---|
| spreads | baseline_last10 | 24 | 16.181 | 16.181 | 0.000 |
| spreads | blend | 19 | 17.134 | 16.905 | 1.355 |
| spreads | boosting_mean | 24 | 16.966 | 16.181 | 4.850 |
| spreads | ridge | 24 | 16.714 | 16.181 | 3.293 |
| totals | baseline_last10 | 24 | 17.071 | 17.071 | 0.000 |
| totals | blend | 19 | 17.446 | 18.126 | -3.754 |
| totals | boosting_mean | 24 | 18.210 | 17.071 | 6.672 |
| totals | ridge | 24 | 16.969 | 17.071 | -0.594 |

### Game total and margin against the line

| market_key | model | predictions | mae | line_mae | baseline_mae | sides_taken | side_hit_rate | exchange_games | exchange_mae |
|---|---|---|---|---|---|---|---|---|---|
| spreads | baseline_last10 | 24 | 16.181 | 16.438 | 16.181 | 23 | 0.565 | 0 |  |
| spreads | blend | 19 | 17.134 | 17.447 | 16.905 | 19 | 0.632 | 0 |  |
| spreads | boosting_mean | 24 | 16.966 | 16.438 | 16.181 | 24 | 0.583 | 0 |  |
| spreads | ridge | 24 | 16.714 | 16.438 | 16.181 | 24 | 0.542 | 0 |  |
| totals | baseline_last10 | 24 | 17.071 | 16.354 | 17.071 | 23 | 0.391 | 0 |  |
| totals | blend | 19 | 17.446 | 15.921 | 18.126 | 19 | 0.368 | 0 |  |
| totals | boosting_mean | 24 | 18.210 | 16.354 | 17.071 | 24 | 0.375 | 0 |  |
| totals | ridge | 24 | 16.969 | 16.354 | 17.071 | 24 | 0.458 | 0 |  |

### Home win probability

| games_covered | source | games | brier | log_loss |
|---|---|---|---|---|
| all | baseline_last10 | 24 | 0.233 | 0.658 |
| all | blend | 19 | 0.248 | 0.688 |
| all | logistic | 24 | 0.255 | 0.702 |
| games with a moneyline | baseline_last10 | 24 | 0.233 | 0.658 |
| games with a moneyline | blend | 19 | 0.248 | 0.688 |
| games with a moneyline | logistic | 24 | 0.255 | 0.702 |
| games with a moneyline | sportsbooks | 24 | 0.212 | 0.610 |
| games with a moneyline | prediction_markets | 24 | 0.213 | 0.611 |
