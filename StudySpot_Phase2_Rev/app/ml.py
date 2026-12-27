"""Unsupervised discovery using only observed venue features.

K-Means is fitted on the current catalog. Similar venues use nearest-neighbor
distance in the fitted feature space. Neither algorithm learns a user's
satisfaction label or measures recommendation accuracy.
"""
from functools import lru_cache
from statistics import mean, median

import numpy as np
from sklearn.cluster import KMeans
from sklearn.impute import SimpleImputer
from sklearn.metrics import silhouette_score
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

from .recommend import facility_fit


FEATURE_NAMES = (
    "reported_mid_price_rp",
    "campus_straight_line_km",
    "reported_wifi_quality",
    "reported_outlet_availability",
    "reported_cooling",
    "indoor_seating",
    "outdoor_seating",
)
METHOD = "kmeans_segments_and_nearest_neighbors"
LIMITATIONS = (
    "Unsupervised clusters measure similarity among reported attributes, "
    "not suitability, user satisfaction, crowd level, or recommendation accuracy.",
    "Source data and coordinates are researcher-reported, not independently "
    "field-verified. Unknown values are median-imputed and flagged.",
    "Noise and suitability for studying in groups have not been measured "
    "and are excluded from the feature set.",
)


def feature_values(place):
    low, high = place.get("price_min"), place.get("price_max")
    price = (float(low) + float(high)) / 2 if low is not None and high is not None else None
    seat = place.get("seating")
    indoor = None if seat is None else float(seat in ("Indoor", "Indoor and outdoor"))
    outdoor = None if seat is None else float(seat in ("Outdoor", "Indoor and outdoor", "Rooftop"))
    return (
        price,
        float(place["campus_distance_km"]) if place.get("campus_distance_km") is not None else None,
        facility_fit(place, "wifi"),
        facility_fit(place, "outlets"),
        facility_fit(place, "ac"),
        indoor,
        outdoor,
    )


def _fingerprint(places):
    # Content fingerprint automatically invalidates the cached model on edits.
    return tuple(
        sorted(
            ((int(p["id"]), str(p["name"]), *feature_values(p)) for p in places),
            key=lambda row: row[0],
        )
    )


@lru_cache(maxsize=4)
def _trained(rows):
    if len(rows) < 8:
        raise ValueError("At least 8 venue observations are needed for model evaluation.")
    ids = [row[0] for row in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("Venue identifiers must be unique.")
    raw = np.array([[np.nan if v is None else float(v) for v in row[2:]] for row in rows])
    counts = np.isnan(raw).sum(axis=0).astype(int).tolist()
    imputer = SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)
    scaled = StandardScaler().fit_transform(imputer.fit_transform(raw))

    # Choose a small, interpretable K by *internal* silhouette; no label leakage.
    candidates = []
    for k in range(2, min(6, len(rows) // 4) + 1):
        candidate = KMeans(n_clusters=k, n_init=20, random_state=42).fit(scaled)
        sizes = np.bincount(candidate.labels_, minlength=k)
        if min(sizes) < 3:
            continue
        score = float(silhouette_score(scaled, candidate.labels_))
        candidates.append((score, k, candidate))
    if not candidates:
        raise ValueError("No cluster size met the minimum three venues per cluster.")
    _, k, clusterer = max(candidates, key=lambda candidate: (candidate[0], -candidate[1]))
    silhouette = float(silhouette_score(scaled, clusterer.labels_))
    neighbors = NearestNeighbors(metric="euclidean").fit(scaled)
    labels = tuple(int(x) + 1 for x in clusterer.labels_)
    groups = []
    for cluster_id in range(1, k + 1):
        members = [i for i, label in enumerate(labels) if label == cluster_id]
        known_prices = [raw[i, 0] for i in members if not np.isnan(raw[i, 0])]
        known_distances = [raw[i, 1] for i in members if not np.isnan(raw[i, 1])]
        groups.append(
            {
                "cluster_id": cluster_id,
                "count": len(members),
                "median_reported_price_rp": (
                    int(round(median(known_prices))) if known_prices else None
                ),
                "mean_campus_distance_km": (
                    round(mean(known_distances), 2) if known_distances else None
                ),
                "example_place_names": [rows[i][1] for i in members[:3]],
            }
        )
    return {
        "ids": ids,
        "labels": labels,
        "matrix": scaled,
        "neighbors": neighbors,
        "clusterer": clusterer,
        "silhouette": silhouette,
        "k": k,
        "groups": groups,
        "missing": dict(zip(FEATURE_NAMES, counts)),
        "n_transformed_features": int(scaled.shape[1]),
    }


def model_for(places):
    return _trained(_fingerprint(places))


def summary(places):
    model = model_for(places)
    return {
        "method": METHOD,
        "learning_type": "unsupervised",
        "model_fitted": True,
        "is_supervised_prediction": False,
        "training_venues": len(model["ids"]),
        "feature_names": list(FEATURE_NAMES),
        "features_after_missing_indicators": model["n_transformed_features"],
        "missing_values_by_feature": model["missing"],
        "chosen_k": model["k"],
        "cluster_size_minimum": 3,
        "selection": "highest within-sample silhouette among k=2..6 with >=3 venues per cluster",
        "silhouette_score_internal": round(model["silhouette"], 4),
        "user_satisfaction_accuracy": None,
        "clusters": model["groups"],
        "limitations": list(LIMITATIONS),
    }


def cluster_by_place(places):
    model = model_for(places)
    return dict(zip(model["ids"], model["labels"]))


def similar_places(places, place_id, limit=5):
    model = model_for(places)
    if place_id not in model["ids"]:
        raise KeyError(place_id)
    index = model["ids"].index(place_id)
    n = len(model["ids"])  # include every tied neighbor before removing self
    distances, indices = model["neighbors"].kneighbors(
        model["matrix"][index].reshape(1, -1), n_neighbors=n
    )
    by_id = {int(p["id"]): p for p in places}
    found = []
    for d, i in zip(distances[0], indices[0]):
        venue_id = model["ids"][int(i)]
        if venue_id == place_id:
            continue
        found.append(
            {
                "id": venue_id,
                "name": by_id[venue_id]["name"],
                "cluster_id": model["labels"][int(i)],
                "feature_distance": round(float(d), 5),
                "campus_distance_km": by_id[venue_id].get("campus_distance_km"),
            }
        )
        if len(found) >= limit:
            break
    return {
        "method": "fitted_nearest_neighbors_euclidean",
        "venue_id": place_id,
        "cluster_id": model["labels"][index],
        "similar": found,
        "feature_distance_note": "Dimensionless distance after median-imputation and standardization; lower means more similar.",
        "limitations": list(LIMITATIONS),
    }
