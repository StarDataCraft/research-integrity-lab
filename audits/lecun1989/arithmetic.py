"""LAB FILE. Rebuilds the README's unit, connection and parameter counts from the layer
shapes it describes, and checks the total number of presentations."""
import json

h1 = dict(units=8 * 8 * 12, conn=8 * 8 * 12 * 26, par=8 * 8 * 12 + 25 * 12)
h2 = dict(units=4 * 4 * 12, conn=4 * 4 * 12 * (8 * 25 + 1), par=12 * 200 + 4 * 4 * 12)
h3 = dict(units=30, conn=30 * 192 + 30, par=30 * 192 + 30)
o = dict(units=10, conn=30 * 10 + 10, par=30 * 10 + 10)
tot = {k: sum(x[k] for x in (h1, h2, h3, o)) for k in h1}
print("RIL " + json.dumps(dict(h1_units=h1["units"], h1_conn=h1["conn"], h1_par=h1["par"], h2_units=h2["units"], h2_conn=h2["conn"], h2_par=h2["par"],
                               units_with_input=tot["units"] + 256, connections=tot["conn"], parameters=tot["par"], presentations=23 * 7291)))
