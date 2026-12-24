# Results

Written by `python -m models.run_results`. Averages and counts only.

Backtest and live predictions are reported apart. A backtest row was predicted by a model trained only on earlier games; a live row was saved before tip-off.

The sportsbook line is a snapshot from up to a few hours before tip-off, not the closing line. Lines are saved for game markets and player points only.

## What was scored

Players:

| prediction_mode | games | predictions | first_date | last_date |
|---|---|---|---|---|
| backtest | 4,283 | 7,332,880 | 2023-11-09 | 2026-12-22 |
| live | 5 | 5,724 | 2026-12-21 | 2026-12-22 |

Teams:

| prediction_mode | games | predictions | first_date | last_date |
|---|---|---|---|---|
| backtest | 4,109 | 45,199 | 2023-12-04 | 2026-12-22 |
| live | 5 | 40 | 2026-12-21 | 2026-12-22 |

## Backtest

![player error, backtest](player_error_backtest.png)

![points against line, backtest](points_against_line_backtest.png)

![points by minutes, backtest](points_by_minutes_backtest.png)

![win probability calibration, backtest](win_probability_calibration_backtest.png)

### Player markets against the baseline

| market_key | model | predictions | mae | baseline_mae | difference_pct |
|---|---|---|---|---|---|
| player_assists | baseline_last10 | 91,661 | 1.364 | 1.364 | 0.000 |
| player_assists | baseline_median10 | 91,661 | 1.355 | 1.364 | -0.660 |
| player_assists | blend | 91,661 | 1.288 | 1.364 | -5.582 |
| player_assists | blend_mean | 91,661 | 1.330 | 1.364 | -2.511 |
| player_assists | boosting | 91,661 | 1.304 | 1.364 | -4.436 |
| player_assists | boosting_mean | 91,661 | 1.336 | 1.364 | -2.066 |
| player_assists | poisson_median | 91,661 | 1.287 | 1.364 | -5.623 |
| player_assists | ridge | 91,661 | 1.331 | 1.364 | -2.393 |
| player_blocks | baseline_last10 | 91,661 | 0.516 | 0.516 | 0.000 |
| player_blocks | baseline_median10 | 91,661 | 0.442 | 0.516 | -14.316 |
| player_blocks | blend | 91,661 | 0.422 | 0.516 | -18.280 |
| player_blocks | blend_mean | 91,661 | 0.525 | 0.516 | 1.725 |
| player_blocks | boosting | 91,661 | 0.461 | 0.516 | -10.763 |
| player_blocks | boosting_mean | 91,661 | 0.533 | 0.516 | 3.190 |
| player_blocks | poisson_median | 91,661 | 0.420 | 0.516 | -18.593 |
| player_blocks | ridge | 91,661 | 0.531 | 0.516 | 2.824 |
| player_fantasy_draftkings | baseline_last10 | 91,661 | 7.868 | 7.868 | 0.000 |
| player_fantasy_draftkings | blend_mean | 91,661 | 7.543 | 7.868 | -4.123 |
| player_fantasy_draftkings | boosting_mean | 91,661 | 7.567 | 7.868 | -3.818 |
| player_fantasy_draftkings | ridge | 91,661 | 7.567 | 7.868 | -3.818 |
| player_fantasy_fanduel | baseline_last10 | 91,661 | 7.903 | 7.903 | 0.000 |
| player_fantasy_fanduel | blend_mean | 91,661 | 7.576 | 7.903 | -4.136 |
| player_fantasy_fanduel | boosting_mean | 91,661 | 7.605 | 7.903 | -3.779 |
| player_fantasy_fanduel | ridge | 91,661 | 7.600 | 7.903 | -3.842 |
| player_points | baseline_last10 | 91,661 | 4.671 | 4.671 | 0.000 |
| player_points | baseline_median10 | 91,661 | 4.721 | 4.671 | 1.069 |
| player_points | blend | 91,661 | 4.466 | 4.671 | -4.398 |
| player_points | blend_mean | 91,661 | 4.502 | 4.671 | -3.632 |
| player_points | boosting | 91,661 | 4.471 | 4.671 | -4.293 |
| player_points | boosting_mean | 91,661 | 4.523 | 4.671 | -3.168 |
| player_points | poisson_median | 91,661 | 4.490 | 4.671 | -3.879 |
| player_points | ridge | 91,661 | 4.518 | 4.671 | -3.290 |
| player_points_assists | baseline_last10 | 91,661 | 5.159 | 5.159 | 0.000 |
| player_points_assists | blend_mean | 91,661 | 4.949 | 5.159 | -4.078 |
| player_points_assists | boosting_mean | 91,661 | 4.971 | 5.159 | -3.642 |
| player_points_assists | ridge | 91,661 | 4.965 | 5.159 | -3.766 |
| player_points_rebounds | baseline_last10 | 91,661 | 5.660 | 5.660 | 0.000 |
| player_points_rebounds | blend_mean | 91,661 | 5.438 | 5.660 | -3.927 |
| player_points_rebounds | boosting_mean | 91,661 | 5.459 | 5.660 | -3.562 |
| player_points_rebounds | ridge | 91,661 | 5.461 | 5.660 | -3.520 |
| player_points_rebounds_assists | baseline_last10 | 91,661 | 6.177 | 6.177 | 0.000 |
| player_points_rebounds_assists | blend_mean | 91,661 | 5.912 | 6.177 | -4.294 |
| player_points_rebounds_assists | boosting_mean | 91,661 | 5.934 | 6.177 | -3.941 |
| player_points_rebounds_assists | ridge | 91,661 | 5.933 | 6.177 | -3.952 |
| player_rebounds | baseline_last10 | 91,661 | 1.934 | 1.934 | 0.000 |
| player_rebounds | baseline_median10 | 91,661 | 1.946 | 1.934 | 0.634 |
| player_rebounds | blend | 91,661 | 1.847 | 1.934 | -4.499 |
| player_rebounds | blend_mean | 91,661 | 1.879 | 1.934 | -2.860 |
| player_rebounds | boosting | 91,661 | 1.860 | 1.934 | -3.859 |
| player_rebounds | boosting_mean | 91,661 | 1.884 | 1.934 | -2.615 |
| player_rebounds | poisson_median | 91,661 | 1.846 | 1.934 | -4.543 |
| player_rebounds | ridge | 91,661 | 1.889 | 1.934 | -2.349 |
| player_rebounds_assists | baseline_last10 | 91,661 | 2.673 | 2.673 | 0.000 |
| player_rebounds_assists | blend_mean | 91,661 | 2.576 | 2.673 | -3.602 |
| player_rebounds_assists | boosting_mean | 91,661 | 2.584 | 2.673 | -3.320 |
| player_rebounds_assists | ridge | 91,661 | 2.585 | 2.673 | -3.267 |
| player_steals | baseline_last10 | 91,661 | 0.717 | 0.717 | 0.000 |
| player_steals | baseline_median10 | 91,661 | 0.675 | 0.717 | -5.773 |
| player_steals | blend | 91,661 | 0.638 | 0.717 | -10.986 |
| player_steals | blend_mean | 91,661 | 0.705 | 0.717 | -1.609 |
| player_steals | boosting | 91,661 | 0.748 | 0.717 | 4.363 |
| player_steals | boosting_mean | 91,661 | 0.706 | 0.717 | -1.471 |
| player_steals | poisson_median | 91,661 | 0.637 | 0.717 | -11.058 |
| player_steals | ridge | 91,661 | 0.705 | 0.717 | -1.679 |
| player_threes | baseline_last10 | 91,661 | 0.894 | 0.894 | 0.000 |
| player_threes | baseline_median10 | 91,661 | 0.868 | 0.894 | -2.890 |
| player_threes | blend | 91,661 | 0.825 | 0.894 | -7.719 |
| player_threes | blend_mean | 91,661 | 0.883 | 0.894 | -1.259 |
| player_threes | boosting | 91,661 | 0.837 | 0.894 | -6.319 |
| player_threes | boosting_mean | 91,661 | 0.886 | 0.894 | -0.836 |
| player_threes | poisson_median | 91,661 | 0.824 | 0.894 | -7.773 |
| player_threes | ridge | 91,661 | 0.885 | 0.894 | -1.047 |
| player_turnovers | baseline_last10 | 91,661 | 0.903 | 0.903 | 0.000 |
| player_turnovers | baseline_median10 | 91,661 | 0.878 | 0.903 | -2.742 |
| player_turnovers | blend | 91,661 | 0.822 | 0.903 | -9.025 |
| player_turnovers | blend_mean | 91,661 | 0.873 | 0.903 | -3.307 |
| player_turnovers | boosting | 91,661 | 0.844 | 0.903 | -6.509 |
| player_turnovers | boosting_mean | 91,661 | 0.878 | 0.903 | -2.779 |
| player_turnovers | poisson_median | 91,661 | 0.821 | 0.903 | -9.106 |
| player_turnovers | ridge | 91,661 | 0.873 | 0.903 | -3.329 |

### Player markets against the line

| market_key | model | predictions | mae | line_mae | baseline_mae | sides_taken | side_hit_rate |
|---|---|---|---|---|---|---|---|
| player_points | baseline_last10 | 283 | 5.117 | 4.682 | 5.117 | 277 | 0.444 |
| player_points | baseline_median10 | 283 | 5.235 | 4.682 | 5.117 | 262 | 0.450 |
| player_points | blend | 283 | 4.918 | 4.682 | 5.117 | 282 | 0.489 |
| player_points | blend_mean | 283 | 4.854 | 4.682 | 5.117 | 282 | 0.528 |
| player_points | boosting | 283 | 4.938 | 4.682 | 5.117 | 282 | 0.468 |
| player_points | boosting_mean | 283 | 4.842 | 4.682 | 5.117 | 282 | 0.525 |
| player_points | poisson_median | 283 | 4.866 | 4.682 | 5.117 | 278 | 0.500 |
| player_points | ridge | 283 | 4.878 | 4.682 | 5.117 | 282 | 0.479 |

### Points by minutes group

| minutes_group | model | predictions | mae | baseline_mae |
|---|---|---|---|---|
| under 15 | baseline_last10 | 21,925 | 3.260 | 3.260 |
| under 15 | baseline_median10 | 21,925 | 3.299 | 3.260 |
| under 15 | blend | 21,925 | 3.070 | 3.260 |
| under 15 | blend_mean | 21,925 | 3.147 | 3.260 |
| under 15 | boosting | 21,925 | 3.062 | 3.260 |
| under 15 | boosting_mean | 21,925 | 3.188 | 3.260 |
| under 15 | poisson_median | 21,925 | 3.128 | 3.260 |
| under 15 | ridge | 21,925 | 3.170 | 3.260 |
| 15 to 25 | baseline_last10 | 29,201 | 4.417 | 4.417 |
| 15 to 25 | baseline_median10 | 29,201 | 4.447 | 4.417 |
| 15 to 25 | blend | 29,201 | 4.187 | 4.417 |
| 15 to 25 | blend_mean | 29,201 | 4.234 | 4.417 |
| 15 to 25 | boosting | 29,201 | 4.187 | 4.417 |
| 15 to 25 | boosting_mean | 29,201 | 4.239 | 4.417 |
| 15 to 25 | poisson_median | 29,201 | 4.204 | 4.417 |
| 15 to 25 | ridge | 29,201 | 4.253 | 4.417 |
| 25 to 32 | baseline_last10 | 23,836 | 5.248 | 5.248 |
| 25 to 32 | baseline_median10 | 23,836 | 5.334 | 5.248 |
| 25 to 32 | blend | 23,836 | 5.066 | 5.248 |
| 25 to 32 | blend_mean | 23,836 | 5.072 | 5.248 |
| 25 to 32 | boosting | 23,836 | 5.073 | 5.248 |
| 25 to 32 | boosting_mean | 23,836 | 5.091 | 5.248 |
| 25 to 32 | poisson_median | 23,836 | 5.072 | 5.248 |
| 25 to 32 | ridge | 23,836 | 5.080 | 5.248 |
| 32 and up | baseline_last10 | 16,699 | 6.144 | 6.144 |
| 32 and up | baseline_median10 | 16,699 | 6.193 | 6.144 |
| 32 and up | blend | 16,699 | 5.930 | 6.144 |
| 32 and up | blend_mean | 16,699 | 5.933 | 6.144 |
| 32 and up | boosting | 16,699 | 5.956 | 6.144 |
| 32 and up | boosting_mean | 16,699 | 5.965 | 6.144 |
| 32 and up | poisson_median | 16,699 | 5.949 | 6.144 |
| 32 and up | ridge | 16,699 | 5.947 | 6.144 |

### Game total and margin against the baseline

| market_key | model | predictions | mae | baseline_mae | difference_pct |
|---|---|---|---|---|---|
| spreads | baseline_last10 | 4,109 | 11.754 | 11.754 | 0.000 |
| spreads | blend | 4,109 | 11.409 | 11.754 | -2.936 |
| spreads | boosting_mean | 4,109 | 11.703 | 11.754 | -0.428 |
| spreads | ridge | 4,109 | 11.413 | 11.754 | -2.898 |
| totals | baseline_last10 | 4,109 | 15.831 | 15.831 | 0.000 |
| totals | blend | 4,109 | 15.114 | 15.831 | -4.528 |
| totals | boosting_mean | 4,109 | 15.440 | 15.831 | -2.470 |
| totals | ridge | 4,109 | 15.084 | 15.831 | -4.718 |

### Game total and margin against the line

| market_key | model | predictions | mae | line_mae | baseline_mae | sides_taken | side_hit_rate |
|---|---|---|---|---|---|---|---|
| spreads | baseline_last10 | 22 | 9.609 | 9.841 | 9.609 | 21 | 0.619 |
| spreads | blend | 22 | 9.583 | 9.841 | 9.609 | 22 | 0.636 |
| spreads | boosting_mean | 22 | 9.542 | 9.841 | 9.609 | 22 | 0.636 |
| spreads | ridge | 22 | 9.747 | 9.841 | 9.609 | 22 | 0.636 |
| totals | baseline_last10 | 22 | 13.005 | 14.636 | 13.005 | 22 | 0.636 |
| totals | blend | 22 | 13.611 | 14.636 | 13.005 | 22 | 0.727 |
| totals | boosting_mean | 22 | 13.664 | 14.636 | 13.005 | 22 | 0.682 |
| totals | ridge | 22 | 13.870 | 14.636 | 13.005 | 22 | 0.682 |

### Home win probability

| games_covered | source | games | brier | log_loss |
|---|---|---|---|---|
| all | baseline_last10 | 4,109 | 0.225 | 0.641 |
| all | blend | 4,109 | 0.215 | 0.618 |
| all | logistic | 4,109 | 0.215 | 0.618 |
| games with a moneyline | baseline_last10 | 22 | 0.211 | 0.610 |
| games with a moneyline | blend | 22 | 0.209 | 0.605 |
| games with a moneyline | logistic | 22 | 0.209 | 0.606 |
| games with a moneyline | sportsbooks | 22 | 0.206 | 0.597 |
| games with a moneyline | prediction_markets | 13 | 0.208 | 0.602 |

## Live

![player error, live](player_error_live.png)

![points against line, live](points_against_line_live.png)

![win probability calibration, live](win_probability_calibration_live.png)

### Player markets against the baseline

| market_key | model | predictions | mae | baseline_mae | difference_pct |
|---|---|---|---|---|---|
| player_assists | baseline_last10 | 108 | 1.417 | 1.440 | -1.634 |
| player_assists | baseline_median10 | 108 | 1.477 | 1.440 | 2.527 |
| player_assists | boosting | 108 | 1.449 | 1.440 | 0.603 |
| player_assists | boosting_mean | 108 | 1.440 | 1.440 | -0.002 |
| player_assists | ridge | 108 | 1.438 | 1.440 | -0.204 |
| player_blocks | baseline_last10 | 108 | 0.424 | 0.425 | -0.363 |
| player_blocks | baseline_median10 | 108 | 0.356 | 0.425 | -16.163 |
| player_blocks | boosting | 108 | 0.528 | 0.425 | 24.123 |
| player_blocks | boosting_mean | 108 | 0.472 | 0.425 | 11.089 |
| player_blocks | ridge | 108 | 0.482 | 0.425 | 13.244 |
| player_fantasy_draftkings | baseline_last10 | 108 | 6.828 | 6.915 | -1.262 |
| player_fantasy_draftkings | boosting_mean | 108 | 6.744 | 6.915 | -2.481 |
| player_fantasy_draftkings | ridge | 108 | 6.869 | 6.915 | -0.664 |
| player_fantasy_fanduel | baseline_last10 | 108 | 6.736 | 6.816 | -1.174 |
| player_fantasy_fanduel | boosting_mean | 108 | 6.691 | 6.816 | -1.840 |
| player_fantasy_fanduel | ridge | 108 | 6.724 | 6.816 | -1.351 |
| player_points | baseline_last10 | 108 | 4.543 | 4.507 | 0.799 |
| player_points | baseline_median10 | 108 | 4.421 | 4.507 | -1.899 |
| player_points | boosting | 108 | 4.491 | 4.507 | -0.360 |
| player_points | boosting_mean | 108 | 4.495 | 4.507 | -0.270 |
| player_points | ridge | 108 | 4.518 | 4.507 | 0.240 |
| player_points_assists | baseline_last10 | 108 | 5.014 | 5.039 | -0.487 |
| player_points_assists | boosting_mean | 108 | 4.943 | 5.039 | -1.906 |
| player_points_assists | ridge | 108 | 5.003 | 5.039 | -0.705 |
| player_points_rebounds | baseline_last10 | 108 | 5.193 | 5.212 | -0.366 |
| player_points_rebounds | boosting_mean | 108 | 5.116 | 5.212 | -1.839 |
| player_points_rebounds | ridge | 108 | 5.173 | 5.212 | -0.741 |
| player_points_rebounds_assists | baseline_last10 | 108 | 5.603 | 5.666 | -1.115 |
| player_points_rebounds_assists | boosting_mean | 108 | 5.525 | 5.666 | -2.493 |
| player_points_rebounds_assists | ridge | 108 | 5.590 | 5.666 | -1.349 |
| player_rebounds | baseline_last10 | 108 | 1.749 | 1.785 | -2.009 |
| player_rebounds | baseline_median10 | 108 | 1.801 | 1.785 | 0.902 |
| player_rebounds | boosting | 108 | 1.685 | 1.785 | -5.590 |
| player_rebounds | boosting_mean | 108 | 1.724 | 1.785 | -3.399 |
| player_rebounds | ridge | 108 | 1.719 | 1.785 | -3.710 |
| player_rebounds_assists | baseline_last10 | 108 | 2.369 | 2.431 | -2.557 |
| player_rebounds_assists | boosting_mean | 108 | 2.353 | 2.431 | -3.202 |
| player_rebounds_assists | ridge | 108 | 2.348 | 2.431 | -3.420 |
| player_steals | baseline_last10 | 108 | 0.678 | 0.689 | -1.653 |
| player_steals | baseline_median10 | 108 | 0.657 | 0.689 | -4.598 |
| player_steals | boosting | 108 | 0.694 | 0.689 | 0.776 |
| player_steals | boosting_mean | 108 | 0.669 | 0.689 | -2.891 |
| player_steals | ridge | 108 | 0.658 | 0.689 | -4.577 |
| player_threes | baseline_last10 | 108 | 0.847 | 0.851 | -0.462 |
| player_threes | baseline_median10 | 108 | 0.824 | 0.851 | -3.208 |
| player_threes | boosting | 108 | 0.868 | 0.851 | 2.004 |
| player_threes | boosting_mean | 108 | 0.868 | 0.851 | 1.918 |
| player_threes | ridge | 108 | 0.870 | 0.851 | 2.156 |
| player_turnovers | baseline_last10 | 108 | 1.012 | 1.016 | -0.380 |
| player_turnovers | baseline_median10 | 108 | 1.000 | 1.016 | -1.577 |
| player_turnovers | boosting | 108 | 0.943 | 1.016 | -7.153 |
| player_turnovers | boosting_mean | 108 | 0.961 | 1.016 | -5.425 |
| player_turnovers | ridge | 108 | 0.969 | 1.016 | -4.593 |

### Player markets against the line

| market_key | model | predictions | mae | line_mae | baseline_mae | sides_taken | side_hit_rate |
|---|---|---|---|---|---|---|---|
| player_points | baseline_last10 | 67 | 5.178 | 5.164 | 5.191 | 64 | 0.531 |
| player_points | baseline_median10 | 67 | 5.037 | 5.164 | 5.191 | 63 | 0.540 |
| player_points | boosting | 67 | 5.242 | 5.164 | 5.191 | 66 | 0.545 |
| player_points | boosting_mean | 67 | 5.246 | 5.164 | 5.191 | 66 | 0.545 |
| player_points | ridge | 67 | 5.157 | 5.164 | 5.191 | 66 | 0.591 |

### Points by minutes group

| minutes_group | model | predictions | mae | baseline_mae |
|---|---|---|---|---|
| under 15 | baseline_last10 | 30 | 3.418 | 3.341 |
| under 15 | baseline_median10 | 30 | 3.317 | 3.341 |
| under 15 | boosting | 30 | 3.288 | 3.341 |
| under 15 | boosting_mean | 30 | 3.466 | 3.341 |
| under 15 | ridge | 30 | 3.601 | 3.341 |
| 15 to 25 | baseline_last10 | 36 | 3.939 | 3.894 |
| 15 to 25 | baseline_median10 | 36 | 3.792 | 3.894 |
| 15 to 25 | boosting | 36 | 3.911 | 3.894 |
| 15 to 25 | boosting_mean | 36 | 3.770 | 3.894 |
| 15 to 25 | ridge | 36 | 3.911 | 3.894 |
| 25 to 32 | baseline_last10 | 26 | 4.485 | 4.485 |
| 25 to 32 | baseline_median10 | 26 | 4.558 | 4.485 |
| 25 to 32 | boosting | 26 | 4.561 | 4.485 |
| 25 to 32 | boosting_mean | 26 | 4.486 | 4.485 |
| 25 to 32 | ridge | 26 | 4.481 | 4.485 |
| 32 and up | baseline_last10 | 16 | 8.106 | 8.106 |
| 32 and up | baseline_median10 | 16 | 7.688 | 8.106 |
| 32 and up | boosting | 16 | 7.935 | 8.106 |
| 32 and up | boosting_mean | 16 | 8.069 | 8.106 |
| 32 and up | ridge | 16 | 7.661 | 8.106 |

### Game total and margin against the baseline

| market_key | model | predictions | mae | baseline_mae | difference_pct |
|---|---|---|---|---|---|
| spreads | baseline_last10 | 5 | 13.430 | 13.430 | 0.000 |
| spreads | boosting_mean | 5 | 15.333 | 13.430 | 14.168 |
| spreads | ridge | 5 | 13.459 | 13.430 | 0.216 |
| totals | baseline_last10 | 5 | 13.060 | 13.060 | 0.000 |
| totals | boosting_mean | 5 | 17.056 | 13.060 | 30.598 |
| totals | ridge | 5 | 16.334 | 13.060 | 25.068 |

### Game total and margin against the line

| market_key | model | predictions | mae | line_mae | baseline_mae | sides_taken | side_hit_rate |
|---|---|---|---|---|---|---|---|
| spreads | baseline_last10 | 5 | 13.430 | 12.600 | 13.430 | 4 | 0.500 |
| spreads | boosting_mean | 5 | 15.333 | 12.600 | 13.430 | 5 | 0.400 |
| spreads | ridge | 5 | 13.459 | 12.600 | 13.430 | 5 | 0.200 |
| totals | baseline_last10 | 5 | 13.060 | 18.000 | 13.060 | 5 | 0.800 |
| totals | boosting_mean | 5 | 17.056 | 18.000 | 13.060 | 5 | 0.400 |
| totals | ridge | 5 | 16.334 | 18.000 | 13.060 | 5 | 0.600 |

### Home win probability

| games_covered | source | games | brier | log_loss |
|---|---|---|---|---|
| all | baseline_last10 | 5 | 0.238 | 0.668 |
| all | logistic | 5 | 0.247 | 0.688 |
| games with a moneyline | baseline_last10 | 5 | 0.238 | 0.668 |
| games with a moneyline | logistic | 5 | 0.247 | 0.688 |
| games with a moneyline | sportsbooks | 5 | 0.162 | 0.501 |
| games with a moneyline | prediction_markets | 5 | 0.159 | 0.493 |
