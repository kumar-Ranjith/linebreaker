# Results

Written by `python -m models.run_results`. Averages and counts only. The same tables are in `results.json`.

Backtest and live predictions are reported apart. A backtest row was predicted by a model trained only on earlier games; a live row was saved before tip-off.

The sportsbook line is a snapshot from up to a few hours before tip-off, not the closing line. Lines are saved for game markets and player points only.

## What was scored

Players:

| prediction_mode | games | predictions | first_date | last_date |
|---|---|---|---|---|
| backtest | 4,298 | 7,360,160 | 2023-11-09 | 2026-12-23 |
| live | 45 | 76,764 | 2026-12-21 | 2026-12-27 |

Teams:

| prediction_mode | games | predictions | first_date | last_date |
|---|---|---|---|---|
| backtest | 4,127 | 45,397 | 2023-12-04 | 2026-12-25 |
| live | 45 | 480 | 2026-12-21 | 2026-12-27 |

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

| market_key | model | predictions | mae | line_mae | baseline_mae | sides_taken | side_hit_rate | exchange_games | exchange_mae | mae_same_games | line_mae_same_games |
|---|---|---|---|---|---|---|---|---|---|---|---|
| spreads | baseline_last10 | 40 | 13.166 | 13.412 | 13.166 | 39 | 0.590 | 0 |  |  |  |
| spreads | blend | 40 | 13.543 | 13.412 | 13.166 | 40 | 0.550 | 0 |  |  |  |
| spreads | boosting_mean | 40 | 13.791 | 13.412 | 13.166 | 40 | 0.550 | 0 |  |  |  |
| spreads | ridge | 40 | 13.582 | 13.412 | 13.166 | 40 | 0.525 | 0 |  |  |  |
| totals | baseline_last10 | 40 | 15.567 | 15.550 | 15.567 | 39 | 0.487 | 0 |  |  |  |
| totals | blend | 40 | 15.452 | 15.550 | 15.567 | 40 | 0.575 | 0 |  |  |  |
| totals | boosting_mean | 40 | 15.142 | 15.550 | 15.568 | 40 | 0.575 | 0 |  |  |  |
| totals | ridge | 40 | 15.811 | 15.550 | 15.568 | 40 | 0.475 | 0 |  |  |  |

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
| player_assists | baseline_last10 | 996 | 1.275 | 1.284 | -0.662 |
| player_assists | baseline_median10 | 996 | 1.282 | 1.284 | -0.126 |
| player_assists | blend | 888 | 1.194 | 1.265 | -5.613 |
| player_assists | blend_mean | 888 | 1.223 | 1.265 | -3.297 |
| player_assists | boosting | 996 | 1.238 | 1.284 | -3.576 |
| player_assists | boosting_mean | 996 | 1.253 | 1.284 | -2.374 |
| player_assists | poisson_median | 888 | 1.194 | 1.265 | -5.613 |
| player_assists | ridge | 996 | 1.246 | 1.284 | -2.910 |
| player_blocks | baseline_last10 | 996 | 0.470 | 0.470 | -0.018 |
| player_blocks | baseline_median10 | 996 | 0.380 | 0.470 | -19.181 |
| player_blocks | blend | 888 | 0.361 | 0.475 | -23.895 |
| player_blocks | blend_mean | 888 | 0.473 | 0.475 | -0.339 |
| player_blocks | boosting | 996 | 0.425 | 0.470 | -9.559 |
| player_blocks | boosting_mean | 996 | 0.477 | 0.470 | 1.661 |
| player_blocks | poisson_median | 888 | 0.361 | 0.475 | -23.895 |
| player_blocks | ridge | 996 | 0.472 | 0.470 | 0.448 |
| player_fantasy_draftkings | baseline_last10 | 996 | 7.437 | 7.472 | -0.467 |
| player_fantasy_draftkings | blend_mean | 888 | 7.285 | 7.540 | -3.371 |
| player_fantasy_draftkings | boosting_mean | 996 | 7.226 | 7.472 | -3.289 |
| player_fantasy_draftkings | ridge | 996 | 7.234 | 7.472 | -3.188 |
| player_fantasy_fanduel | baseline_last10 | 996 | 7.476 | 7.510 | -0.460 |
| player_fantasy_fanduel | blend_mean | 888 | 7.330 | 7.595 | -3.485 |
| player_fantasy_fanduel | boosting_mean | 996 | 7.265 | 7.510 | -3.261 |
| player_fantasy_fanduel | ridge | 996 | 7.261 | 7.510 | -3.318 |
| player_points | baseline_last10 | 996 | 4.466 | 4.467 | -0.021 |
| player_points | baseline_median10 | 996 | 4.525 | 4.467 | 1.299 |
| player_points | blend | 888 | 4.318 | 4.462 | -3.242 |
| player_points | blend_mean | 888 | 4.339 | 4.462 | -2.761 |
| player_points | boosting | 996 | 4.342 | 4.467 | -2.806 |
| player_points | boosting_mean | 996 | 4.360 | 4.467 | -2.404 |
| player_points | poisson_median | 888 | 4.297 | 4.462 | -3.697 |
| player_points | ridge | 996 | 4.369 | 4.467 | -2.196 |
| player_points_assists | baseline_last10 | 996 | 4.899 | 4.915 | -0.323 |
| player_points_assists | blend_mean | 888 | 4.724 | 4.900 | -3.587 |
| player_points_assists | boosting_mean | 996 | 4.753 | 4.915 | -3.291 |
| player_points_assists | ridge | 996 | 4.764 | 4.915 | -3.055 |
| player_points_rebounds | baseline_last10 | 996 | 5.424 | 5.442 | -0.336 |
| player_points_rebounds | blend_mean | 888 | 5.335 | 5.470 | -2.467 |
| player_points_rebounds | boosting_mean | 996 | 5.322 | 5.442 | -2.193 |
| player_points_rebounds | ridge | 996 | 5.319 | 5.442 | -2.263 |
| player_points_rebounds_assists | baseline_last10 | 996 | 5.904 | 5.931 | -0.458 |
| player_points_rebounds_assists | blend_mean | 888 | 5.777 | 5.963 | -3.115 |
| player_points_rebounds_assists | boosting_mean | 996 | 5.751 | 5.931 | -3.039 |
| player_points_rebounds_assists | ridge | 996 | 5.752 | 5.931 | -3.017 |
| player_rebounds | baseline_last10 | 996 | 1.859 | 1.866 | -0.396 |
| player_rebounds | baseline_median10 | 996 | 1.837 | 1.866 | -1.536 |
| player_rebounds | blend | 888 | 1.773 | 1.876 | -5.498 |
| player_rebounds | blend_mean | 888 | 1.814 | 1.876 | -3.292 |
| player_rebounds | boosting | 996 | 1.785 | 1.866 | -4.318 |
| player_rebounds | boosting_mean | 996 | 1.799 | 1.866 | -3.575 |
| player_rebounds | poisson_median | 888 | 1.770 | 1.876 | -5.630 |
| player_rebounds | ridge | 996 | 1.806 | 1.866 | -3.228 |
| player_rebounds_assists | baseline_last10 | 996 | 2.524 | 2.540 | -0.638 |
| player_rebounds_assists | blend_mean | 888 | 2.452 | 2.553 | -3.958 |
| player_rebounds_assists | boosting_mean | 996 | 2.437 | 2.540 | -4.047 |
| player_rebounds_assists | ridge | 996 | 2.436 | 2.540 | -4.099 |
| player_steals | baseline_last10 | 996 | 0.694 | 0.696 | -0.311 |
| player_steals | baseline_median10 | 996 | 0.648 | 0.696 | -6.900 |
| player_steals | blend | 888 | 0.618 | 0.697 | -11.297 |
| player_steals | blend_mean | 888 | 0.683 | 0.697 | -1.962 |
| player_steals | boosting | 996 | 0.734 | 0.696 | 5.431 |
| player_steals | boosting_mean | 996 | 0.685 | 0.696 | -1.564 |
| player_steals | poisson_median | 888 | 0.618 | 0.697 | -11.297 |
| player_steals | ridge | 996 | 0.680 | 0.696 | -2.303 |
| player_threes | baseline_last10 | 996 | 0.863 | 0.863 | -0.026 |
| player_threes | baseline_median10 | 996 | 0.834 | 0.863 | -3.375 |
| player_threes | blend | 888 | 0.797 | 0.865 | -7.822 |
| player_threes | blend_mean | 888 | 0.853 | 0.865 | -1.374 |
| player_threes | boosting | 996 | 0.826 | 0.863 | -4.365 |
| player_threes | boosting_mean | 996 | 0.858 | 0.863 | -0.680 |
| player_threes | poisson_median | 888 | 0.797 | 0.865 | -7.822 |
| player_threes | ridge | 996 | 0.856 | 0.863 | -0.836 |
| player_turnovers | baseline_last10 | 996 | 0.912 | 0.914 | -0.261 |
| player_turnovers | baseline_median10 | 996 | 0.885 | 0.914 | -3.256 |
| player_turnovers | blend | 888 | 0.815 | 0.902 | -9.604 |
| player_turnovers | blend_mean | 888 | 0.849 | 0.902 | -5.912 |
| player_turnovers | boosting | 996 | 0.828 | 0.914 | -9.399 |
| player_turnovers | boosting_mean | 996 | 0.861 | 0.914 | -5.810 |
| player_turnovers | poisson_median | 888 | 0.815 | 0.902 | -9.604 |
| player_turnovers | ridge | 996 | 0.860 | 0.914 | -5.987 |

### Player markets against the line

| market_key | model | predictions | mae | line_mae | baseline_mae | sides_taken | side_hit_rate |
|---|---|---|---|---|---|---|---|
| player_points | baseline_last10 | 577 | 5.211 | 5.062 | 5.213 | 567 | 0.529 |
| player_points | baseline_median10 | 577 | 5.319 | 5.062 | 5.213 | 531 | 0.533 |
| player_points | blend | 510 | 5.101 | 5.048 | 5.216 | 510 | 0.522 |
| player_points | blend_mean | 510 | 5.094 | 5.048 | 5.216 | 510 | 0.549 |
| player_points | boosting | 577 | 5.120 | 5.062 | 5.213 | 576 | 0.536 |
| player_points | boosting_mean | 577 | 5.097 | 5.062 | 5.213 | 576 | 0.540 |
| player_points | poisson_median | 510 | 5.025 | 5.048 | 5.216 | 506 | 0.565 |
| player_points | ridge | 577 | 5.116 | 5.062 | 5.213 | 576 | 0.549 |

### Points by minutes group

| minutes_group | model | predictions | mae | baseline_mae |
|---|---|---|---|---|
| under 15 | baseline_last10 | 277 | 3.153 | 3.143 |
| under 15 | baseline_median10 | 277 | 3.240 | 3.143 |
| under 15 | blend | 247 | 3.001 | 3.119 |
| under 15 | blend_mean | 247 | 3.016 | 3.119 |
| under 15 | boosting | 277 | 3.045 | 3.143 |
| under 15 | boosting_mean | 277 | 3.073 | 3.143 |
| under 15 | poisson_median | 247 | 3.024 | 3.119 |
| under 15 | ridge | 277 | 3.096 | 3.143 |
| 15 to 25 | baseline_last10 | 319 | 4.299 | 4.310 |
| 15 to 25 | baseline_median10 | 319 | 4.298 | 4.310 |
| 15 to 25 | blend | 283 | 4.242 | 4.363 |
| 15 to 25 | blend_mean | 283 | 4.310 | 4.363 |
| 15 to 25 | boosting | 319 | 4.193 | 4.310 |
| 15 to 25 | boosting_mean | 319 | 4.261 | 4.310 |
| 15 to 25 | poisson_median | 283 | 4.233 | 4.363 |
| 15 to 25 | ridge | 319 | 4.281 | 4.310 |
| 25 to 32 | baseline_last10 | 237 | 4.842 | 4.843 |
| 25 to 32 | baseline_median10 | 237 | 4.833 | 4.843 |
| 25 to 32 | blend | 211 | 4.602 | 4.887 |
| 25 to 32 | blend_mean | 211 | 4.608 | 4.887 |
| 25 to 32 | boosting | 237 | 4.601 | 4.843 |
| 25 to 32 | boosting_mean | 237 | 4.556 | 4.843 |
| 25 to 32 | poisson_median | 211 | 4.498 | 4.887 |
| 25 to 32 | ridge | 237 | 4.598 | 4.843 |
| 32 and up | baseline_last10 | 163 | 6.479 | 6.479 |
| 32 and up | baseline_median10 | 163 | 6.706 | 6.479 |
| 32 and up | blend | 147 | 6.267 | 6.301 |
| 32 and up | blend_mean | 147 | 6.232 | 6.301 |
| 32 and up | boosting | 163 | 6.460 | 6.479 |
| 32 and up | boosting_mean | 163 | 6.454 | 6.479 |
| 32 and up | poisson_median | 147 | 6.272 | 6.301 |
| 32 and up | ridge | 163 | 6.372 | 6.479 |

### Game total and margin against the baseline

| market_key | model | predictions | mae | baseline_mae | difference_pct |
|---|---|---|---|---|---|
| spreads | baseline_last10 | 45 | 13.213 | 13.213 | 0.000 |
| spreads | blend | 40 | 13.161 | 13.186 | -0.193 |
| spreads | boosting_mean | 45 | 13.429 | 13.213 | 1.631 |
| spreads | ridge | 45 | 13.441 | 13.213 | 1.725 |
| totals | baseline_last10 | 45 | 15.511 | 15.511 | 0.000 |
| totals | blend | 40 | 13.952 | 15.817 | -11.793 |
| totals | boosting_mean | 45 | 14.891 | 15.511 | -3.999 |
| totals | ridge | 45 | 14.095 | 15.511 | -9.129 |

### Game total and margin against the line

| market_key | model | predictions | mae | line_mae | baseline_mae | sides_taken | side_hit_rate | exchange_games | exchange_mae | mae_same_games | line_mae_same_games |
|---|---|---|---|---|---|---|---|---|---|---|---|
| spreads | baseline_last10 | 45 | 13.213 | 13.400 | 13.213 | 43 | 0.605 | 21 | 9.929 | 9.821 | 9.929 |
| spreads | blend | 40 | 13.161 | 13.500 | 13.186 | 39 | 0.641 | 21 | 9.929 | 9.566 | 9.929 |
| spreads | boosting_mean | 45 | 13.429 | 13.400 | 13.213 | 44 | 0.614 | 21 | 9.929 | 9.386 | 9.929 |
| spreads | ridge | 45 | 13.441 | 13.400 | 13.213 | 44 | 0.591 | 21 | 9.929 | 9.701 | 9.929 |
| totals | baseline_last10 | 45 | 15.511 | 13.822 | 15.511 | 42 | 0.452 | 21 | 11.024 | 13.729 | 10.929 |
| totals | blend | 40 | 13.952 | 13.300 | 15.818 | 38 | 0.500 | 21 | 11.024 | 10.791 | 10.929 |
| totals | boosting_mean | 45 | 14.891 | 13.822 | 15.511 | 43 | 0.465 | 21 | 11.024 | 11.098 | 10.929 |
| totals | ridge | 45 | 14.095 | 13.822 | 15.511 | 43 | 0.512 | 21 | 11.024 | 10.810 | 10.929 |

### Home win probability

| games_covered | source | games | brier | log_loss |
|---|---|---|---|---|
| all | baseline_last10 | 45 | 0.221 | 0.632 |
| all | blend | 40 | 0.232 | 0.657 |
| all | logistic | 45 | 0.238 | 0.670 |
| games with a moneyline | baseline_last10 | 40 | 0.219 | 0.628 |
| games with a moneyline | blend | 40 | 0.232 | 0.657 |
| games with a moneyline | logistic | 40 | 0.237 | 0.668 |
| games with a moneyline | sportsbooks | 40 | 0.226 | 0.652 |
| games with a moneyline | prediction_markets | 40 | 0.227 | 0.655 |
