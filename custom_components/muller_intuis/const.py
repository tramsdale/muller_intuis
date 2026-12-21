DOMAIN = "muller_intuis"

CONF_USERNAME = "username"
CONF_PASSWORD = "password"
CONF_CLIENT_ID = "client_id"
CONF_CLIENT_SECRET = "client_secret"

# Measure types requested from the getmeasure API, in order. The API returns
# one value per type for each time step, in this same order - so the index
# of a type here is the index of its value in each returned sub-list.
#
# Note these overlap: sum_energy_elec is the room's total (heating + hot
# water), and sum_energy_elec$0/$1/$2 split that same total by tariff
# period. Adding them all together counts the same energy about 3 times.
MEASURE_TYPES = [
    "sum_energy_elec_hot_water",
    "sum_energy_elec_heating",
    "sum_energy_elec",
    "sum_energy_elec$0",
    "sum_energy_elec$1",
    "sum_energy_elec$2",
]
MEASURE_IDX_HOT_WATER = MEASURE_TYPES.index("sum_energy_elec_hot_water")
MEASURE_IDX_HEATING = MEASURE_TYPES.index("sum_energy_elec_heating")
MEASURE_IDX_TOTAL = MEASURE_TYPES.index("sum_energy_elec")
