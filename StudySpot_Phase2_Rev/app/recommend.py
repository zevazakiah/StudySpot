"""Explainable knowledge-based ranking. This is NOT a trained ML model."""
from typing import Literal
from math import radians, sin, cos, asin, sqrt
from pydantic import BaseModel, Field, model_validator

class Preferences(BaseModel):
    budget: int = Field(50000, ge=0, le=2000000)
    radius: float = Field(5, gt=0, le=5)
    origin_lat: float | None = Field(None, ge=-90, le=90)
    origin_lon: float | None = Field(None, ge=-180, le=180)
    mode: Literal["individual", "group", "any"] = "any"
    seating: Literal["any", "indoor", "outdoor"] = "any"
    facilities: list[Literal["wifi","outlets","ac"]] = Field(default_factory=lambda: ["wifi","outlets"], max_length=3)

    @model_validator(mode="after")
    def origin_pair_is_complete(self):
        if (self.origin_lat is None) != (self.origin_lon is None):
            raise ValueError("Supply both origin_lat and origin_lon, or neither for BINUS Anggrek.")
        return self

def haversine(lat1, lon1, lat2, lon2):
    dlat, dlon = radians(lat2-lat1), radians(lon2-lon1)
    a = sin(dlat/2)**2 + cos(radians(lat1))*cos(radians(lat2))*sin(dlon/2)**2
    return 6371 * 2 * asin(min(1,sqrt(a)))

def budget_fit(p, budget):
    low, high = p["price_min"], p["price_max"]
    if low is None or high is None:
        return None, "Price range not reported."
    if budget < low:
        return 0, "Reported minimum exceeds your budget."
    if budget >= high:
        return 1, "Reported price range fits your budget."
    return 0.5, "Part of the reported range fits; check menu prices."

def facility_fit(p, key):
    if key == "wifi":
        val = p["wifi"]
        return {"Good":1,"Fair":0.65,"Available (quality unknown)":0.5,"Unavailable":0}.get(val)
    if key == "outlets":
        return {"Many":1,"Moderate":0.75,"Few":0.35,"Available (quantity unknown)":0.5,"Unavailable":0}.get(p["outlets"])
    return {"AC":1,"AC and fan":1,"Fan":0,"No cooling":0}.get(p["cooling"])

def rank(records, prefs):
    results = []
    for p in records:
        components = []
        def add(name, weight, value, reason):
            components.append({"criterion":name,"weight":weight,"fit":value,"reason":reason})
        bf, br = budget_fit(p, prefs.budget)
        add("Budget",25,bf,br)
        dist, distance_basis = None, None
        if prefs.origin_lat is None:
            # 60 campus distances are sourced from research-sheet AA, not independently surveyed.
            if p.get("campus_distance_km") is not None:
                dist = float(p["campus_distance_km"])
                distance_basis = "reported_from_campus"
        elif p.get("latitude") is not None and p.get("longitude") is not None:
            # Coordinates copied from research-sheet notes / Google Maps links.
            dist = haversine(prefs.origin_lat, prefs.origin_lon, p["latitude"], p["longitude"])
            distance_basis = "calculated_from_reported_coordinates"
        if dist is None:
            add("Distance",20,None,"No sourced distance for selected origin; radius not applied to this location.")
        else:
            if dist > prefs.radius:
                continue
            description = ("Research-sheet straight-line distance from BINUS Anggrek; "
                           "coordinates not independently verified." if distance_basis == "reported_from_campus"
                           else "Straight-line distance from supplied origin, using map-reported coordinates.")
            add("Distance",20,max(0,1-dist/prefs.radius),f"{dist:.2f} km. {description}")
        facilities = list(dict.fromkeys(prefs.facilities))
        for f in facilities:
            fv = facility_fit(p,f)
            add({"wifi":"Wi-Fi","outlets":"Power outlets","ac":"Air conditioning"}[f],30/len(facilities),fv,
                "Source has no clear observation." if fv is None else "Based on reported facilities; not measured independently.")
        # 25 points divided among explicit study-mode and seating preferences.
        study = []
        if prefs.mode == "individual":
            nv = {"Quiet":1,"Moderate":0.5,"Noisy":0}.get(p["noise"])
            study.append(("Quiet study",nv,"Noise level not measured." if nv is None else "Reported noise level."))
        elif prefs.mode == "group":
            gf = p["group_friendly"]
            study.append(("Group study",None if gf is None else float(gf),"Group suitability not confirmed." if gf is None else "Reported group suitability."))
        if prefs.seating != "any":
            seat = p["seating"]
            allowed = {"indoor":("Indoor","Indoor and outdoor"),"outdoor":("Outdoor","Indoor and outdoor","Rooftop")}[prefs.seating]
            study.append(("Seating",None if seat is None else float(seat in allowed),"Seating not reported." if seat is None else f"Reported seating: {seat}."))
        for label,fit,reason in study:
            add(label,25/len(study),fit,reason)
        total = sum(c["weight"] for c in components)
        known = sum(c["weight"] for c in components if c["fit"] is not None)
        points = sum(c["weight"]*c["fit"] for c in components if c["fit"] is not None)
        results.append({**p,"score":round(100*points/total,1),"coverage":round(100*known/total,1),
                        "distance_km":None if dist is None else round(dist,2),"distance_basis":distance_basis,"criteria":components})
    # Unknown values earn no points and are separately flagged; not the same as verified failure.
    return sorted(results,key=lambda p:(-p["score"],-p["coverage"],p["name"].casefold()))
