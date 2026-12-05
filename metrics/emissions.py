"""Turning idle time into fuel and CO2, using Natural Resources Canada factors.

  idle fuel (L/h) = 0.6 x engine size in litres       (NRCan "Arriving at Calculations")
  CO2 (kg)        = litres of gasoline x 2.3            (NRCan Auto$mart factsheet 9)

These numbers are MODELLED. We never measured any fuel or exhaust. Always
label them that way on the dashboard and in the pitch.
"""


def idle_fuel_litres(vehicle_idle_s, engine_litres=3.0, idle_l_per_h_per_litre=0.6):
    return vehicle_idle_s / 3600.0 * idle_l_per_h_per_litre * engine_litres


def co2_kg(fuel_litres, co2_kg_per_l=2.3):
    return fuel_litres * co2_kg_per_l


def from_settings(vehicle_idle_s, emissions):
    fuel_l = idle_fuel_litres(vehicle_idle_s, emissions["engine_litres"], emissions["idle_l_per_h_per_litre"])
    return {"fuel_ml": round(fuel_l * 1000, 1), "co2_g": round(co2_kg(fuel_l, emissions["co2_kg_per_l"]) * 1000, 1)}
