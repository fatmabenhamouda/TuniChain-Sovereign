"""Contributors: Feki Aya (3BIS2); Ben Hamouda Fatma (3BIS2); Kebayer Takwa (3BIS2); Almia Nour (3BIS1); Tasnim Hsan (3BIS1)"""

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.metrics import precision_score, recall_score, f1_score
import pandas as pd

class TunisianTelemetryAnomalyEngine:
    '''
    Dual ML Anomaly Detector (IsolationForest + Rolling Z-Score)
    with a reproducible Precision / Recall / F1-Score evaluation harness.
    '''

    def __init__(
        self,
        contamination: float = 0.08,
        random_state: int = 42,
        rolling_window: int = 24,
        z_score_threshold: float = 3.0,
    ):
        self.model = IsolationForest(
            n_estimators=150,
            contamination=contamination,
            random_state=random_state,
        )

        if rolling_window < 2:
            raise ValueError("rolling_window must be at least 2")
        if z_score_threshold <= 0:
            raise ValueError("z_score_threshold must be positive")

        self.rolling_window = rolling_window
        self.z_score_threshold = z_score_threshold

    @staticmethod
    def rolling_z_score_flags(
        values: np.ndarray,
        window: int = 24,
        threshold: float = 3.0,
        min_periods: int = 8,
    ) -> np.ndarray:
        """Flag points whose value is unusual against the preceding rolling window.

        The current point is excluded from its baseline so an anomaly cannot
        dilute its own score. Initial values without enough history are unflagged.
        """
        series = np.asarray(values, dtype=float)

        if series.ndim != 1:
            raise ValueError("values must be a one-dimensional series")
        if window < 2:
            raise ValueError("window must be at least 2")
        if threshold <= 0:
            raise ValueError("threshold must be positive")
        if min_periods < 2 or min_periods > window:
            raise ValueError("min_periods must be between 2 and window")

        flags = np.zeros(series.size, dtype=bool)

        for index, value in enumerate(series):
            history = series[max(0, index - window):index]

            if history.size < min_periods:
                continue

            mean = float(np.mean(history))
            std_dev = float(np.std(history))

            if std_dev == 0.0:
                flags[index] = value != mean
            else:
                flags[index] = abs(value - mean) / std_dev >= threshold

        return flags

    @staticmethod
    def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
        return {
            "detected_anomalies": int(y_pred.sum()),
            "precision": round(
                float(precision_score(y_true, y_pred, zero_division=0)), 4
            ),
            "recall": round(
                float(recall_score(y_true, y_pred, zero_division=0)), 4
            ),
            "f1_score": round(
                float(f1_score(y_true, y_pred, zero_division=0)), 4
            ),
        }

    def fit_and_evaluate_synthetic_benchmark(
        self,
        n_samples: int = 500,
    ) -> dict:
        if n_samples <= 40:
            raise ValueError(
                "n_samples must be greater than 40 to inject the benchmark anomalies"
            )

        rng = np.random.default_rng(42)
        hours = np.linspace(0, 72, n_samples)

        # Normal diurnal Tunisian semi-arid pattern:
        # moisture (%), temperature (C), flow (L/min)
        moisture = (
            58.0
            + 6.0 * np.sin(2 * np.pi * hours / 24.0)
            + rng.normal(0, 1.8, n_samples)
        )
        temp = (
            26.0
            - 5.0 * np.cos(2 * np.pi * hours / 24.0)
            + rng.normal(0, 1.1, n_samples)
        )
        flow = (
            120.0
            + 15.0 * np.sin(2 * np.pi * hours / 12.0)
            + rng.normal(0, 4.0, n_samples)
        )

        y_true = np.zeros(n_samples, dtype=int)

        # Inject 40 true anomalies:
        # pipe burst drops, Sirocco heat spikes, unauthorized pumping
        anomaly_indices = rng.choice(n_samples, size=40, replace=False)

        for idx in anomaly_indices:
            y_true[idx] = 1
            moisture[idx] -= rng.uniform(18.0, 28.0)
            temp[idx] += rng.uniform(8.0, 14.0)
            flow[idx] += rng.uniform(55.0, 95.0)

        X = np.column_stack([moisture, temp, flow])

        isolation_forest_predictions = self.model.fit_predict(X) == -1

        rolling_predictions = np.column_stack([
            self.rolling_z_score_flags(
                X[:, column],
                window=self.rolling_window,
                threshold=self.z_score_threshold,
                min_periods=min(8, self.rolling_window),
            )
            for column in range(X.shape[1])
        ]).any(axis=1)

        combined_predictions = (
            isolation_forest_predictions | rolling_predictions
        )

        isolation_forest_metrics = self._metrics(
            y_true,
            isolation_forest_predictions,
        )
        rolling_metrics = self._metrics(
            y_true,
            rolling_predictions,
        )
        combined_metrics = self._metrics(
            y_true,
            combined_predictions,
        )

        return {
            "samples": n_samples,
            "injected_anomalies": int(y_true.sum()),
            "detected_anomalies": combined_metrics["detected_anomalies"],
            "precision": combined_metrics["precision"],
            "recall": combined_metrics["recall"],
            "f1_score": combined_metrics["f1_score"],
            "isolation_forest": isolation_forest_metrics,
            "rolling_z_score": rolling_metrics,
            "combined": combined_metrics,
            "rolling_window": self.rolling_window,
            "z_score_threshold": self.z_score_threshold,
        }

    @staticmethod
    def forecast_next_value(
        values: np.ndarray,
        window: int = 24,
    ) -> float:
        """Forecast the next value using the mean of the latest observations."""
        series = np.asarray(values, dtype=float)

        if series.ndim != 1:
            raise ValueError("values must be a one-dimensional series")
        if window < 1:
            raise ValueError("window must be at least 1")
        if series.size < window:
            raise ValueError(
                "values must contain at least window observations"
            )
        if not np.isfinite(series).all():
            raise ValueError("values must contain only finite numbers")

        return float(np.mean(series[-window:]))

    def analyze_reading(
        self,
        moisture_pct: float,
        temp_c: float,
        flow_l_min: float,
        history: list[dict[str, float]] | None = None,
    ) -> dict:
        """Classify one reading against a deterministic normal telemetry baseline.

        When prior readings are supplied, Rolling Z-Score is evaluated per
        feature against that node's history. IsolationForest is fitted once on
        a synthetic, anomaly-free diurnal baseline and reused for later calls.
        """
        reading = np.asarray(
            [moisture_pct, temp_c, flow_l_min], dtype=float
        )
        if not np.isfinite(reading).all():
            raise ValueError("reading must contain only finite numbers")

        if not getattr(self, "_inference_model_fitted", False):
            rng = np.random.default_rng(42)
            hours = np.linspace(0, 72, 500)
            baseline = np.column_stack(
                [
                    58.0 + 6.0 * np.sin(2 * np.pi * hours / 24.0)
                    + rng.normal(0, 1.8, hours.size),
                    26.0 - 5.0 * np.cos(2 * np.pi * hours / 24.0)
                    + rng.normal(0, 1.1, hours.size),
                    120.0 + 15.0 * np.sin(2 * np.pi * hours / 12.0)
                    + rng.normal(0, 4.0, hours.size),
                ]
            )
            self.model.fit(baseline)
            self._inference_model_fitted = True

        isolation_forest_flag = bool(self.model.predict(reading.reshape(1, -1))[0] == -1)
        isolation_forest_score = float(
            self.model.score_samples(reading.reshape(1, -1))[0]
        )
        rolling_flags = np.zeros(3, dtype=bool)
        if history:
            history_values = np.asarray(
                [
                    [item["moisture_pct"], item["temp_c"], item["flow_l_min"]]
                    for item in history
                ],
                dtype=float,
            )
            if history_values.ndim != 2 or history_values.shape[1] != 3:
                raise ValueError("history rows must contain the three telemetry features")
            if not np.isfinite(history_values).all():
                raise ValueError("history must contain only finite numbers")
            for column in range(3):
                rolling_flags[column] = self.rolling_z_score_flags(
                    np.append(history_values[:, column], reading[column]),
                    window=self.rolling_window,
                    threshold=self.z_score_threshold,
                    min_periods=min(8, self.rolling_window),
                )[-1]

        rolling_flag = bool(rolling_flags.any())
        anomaly = isolation_forest_flag or rolling_flag
        signal_count = int(isolation_forest_flag) + int(rolling_flag)
        result = {
            "is_anomaly": anomaly,
            "severity": "CRITICAL" if signal_count == 2 else "HIGH" if anomaly else "LOW",
            "anomaly_confidence": round(0.5 + 0.25 * signal_count, 2) if anomaly else 0.05,
            "isolation_forest": isolation_forest_flag,
            "isolation_forest_score": isolation_forest_score,
            "rolling_z_score": rolling_flag,
            "engine": "TunisianTelemetryAnomalyEngine",
        }
        if history and len(history) + 1 >= self.rolling_window:
            values = np.vstack([history_values, reading])
            result["forecast_next"] = {
                "moisture_pct": self.forecast_next_value(
                    values[:, 0], self.rolling_window
                ),
                "temp_c": self.forecast_next_value(
                    values[:, 1], self.rolling_window
                ),
                "flow_l_min": self.forecast_next_value(
                    values[:, 2], self.rolling_window
                ),
            }
        return result

    def fit_and_evaluate_csv(self, csv_path) -> dict:
        """Evaluate Isolation Forest on the later part of a labelled CSV."""
        df = pd.read_csv(csv_path)

        required_columns = {
            "node_code",
            "timestamp",
            "metric_type",
            "value",
            "is_anomaly",
        }
        if not required_columns.issubset(df.columns):
            raise ValueError("CSV is missing required columns")

        keys = ["node_code", "timestamp"]

        # One row per node and timestamp, with one column per metric.
        wide = df.pivot(
            index=keys,
            columns="metric_type",
            values="value",
        ).reset_index()

        labels = df.groupby(keys, as_index=False).agg(
            is_anomaly=("is_anomaly", "first"),
        )

        data = wide.merge(labels, on=keys)
        data["timestamp"] = pd.to_datetime(data["timestamp"], utc=True)
        data = data.sort_values(["timestamp", "node_code"])

        features = ["MOISTURE", "TEMP", "FLOW"]

        if data[features].isna().any().any():
            raise ValueError("CSV contains missing metric values")

        if data["is_anomaly"].nunique() != 2:
            raise ValueError("CSV must contain normal and anomalous observations")

        # Split chronologically: first 70% for training, last 30% for testing.
        timestamps = sorted(data["timestamp"].unique())
        split_index = int(len(timestamps) * 0.7)

        if split_index == 0 or split_index >= len(timestamps):
            raise ValueError("CSV contains too few timestamps")

        split_timestamp = timestamps[split_index]

        train = data[data["timestamp"] < split_timestamp]
        test = data[data["timestamp"] >= split_timestamp]

        X_train = train[features].to_numpy(dtype=float)
        X_test = test[features].to_numpy(dtype=float)
        y_test = test["is_anomaly"].to_numpy(dtype=int)

        if not np.isfinite(X_train).all() or not np.isfinite(X_test).all():
            raise ValueError("CSV contains non-finite metric values")

        self.model.fit(X_train)

        # 1. Isolation Forest : entraîné sur les données d'entraînement
        isolation_forest_predictions = self.model.predict(X_test) == -1

        # 2. Rolling Z-Score : calculé séparément pour chaque nœud
        # afin de ne pas mélanger les séries de télémétrie.
        rolling_predictions = pd.Series(False, index=data.index)

        for _, group in data.groupby("node_code", sort=False):
            node_predictions = np.zeros(len(group), dtype=bool)

            for feature in features:
                flags = self.rolling_z_score_flags(
                    group[feature].to_numpy(dtype=float),
                    window=self.rolling_window,
                    threshold=self.z_score_threshold,
                    min_periods=min(8, self.rolling_window),
                )
                node_predictions |= flags

            rolling_predictions.loc[group.index] = node_predictions

        rolling_test_predictions = rolling_predictions.loc[test.index].to_numpy()

        # 3. Combinaison : anomalie si l'un des deux détecteurs la signale
        combined_predictions = (
            isolation_forest_predictions | rolling_test_predictions
        )

        # Évaluer les trois méthodes sur les mêmes données de test
        isolation_forest_metrics = self._metrics(
            y_test, isolation_forest_predictions
        )
        rolling_metrics = self._metrics(
            y_test, rolling_test_predictions
        )
        combined_metrics = self._metrics(
            y_test, combined_predictions
        )

        return {
            "samples": int(len(data)),
            "true_anomalies": int(data["is_anomaly"].sum()),
            "training_samples": int(len(train)),
            "evaluation_samples": int(len(test)),
            **combined_metrics,
            "isolation_forest": isolation_forest_metrics,
            "rolling_z_score": rolling_metrics,
            "combined": combined_metrics,
        }


if __name__ == "__main__":
    engine = TunisianTelemetryAnomalyEngine()
    metrics = engine.fit_and_evaluate_synthetic_benchmark()
    print("ML Anomaly Evaluation Metrics:", metrics)
