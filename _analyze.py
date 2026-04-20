import pandas as pd

for d in [-1, 0, 1]:
    p = pd.read_csv(f'ROUND_2/prices_round_2_day_{d}.csv', sep=';')
    pep = p[p['product'] == 'INTARIAN_PEPPER_ROOT']
    ash = p[p['product'] == 'ASH_COATED_OSMIUM']
    print(f'Day {d} PEPPER : start={pep.iloc[0]["mid_price"]:.1f}  end={pep.iloc[-1]["mid_price"]:.1f}  min={pep["mid_price"].min():.1f}  max={pep["mid_price"].max():.1f}')
    print(f'Day {d} ASH    : start={ash.iloc[0]["mid_price"]:.1f}  end={ash.iloc[-1]["mid_price"]:.1f}  min={ash["mid_price"].min():.1f}  max={ash["mid_price"].max():.1f}')

# Early-tick simulation for pepper buy-and-hold
print("\nPepper early buys (first 40 ticks, day -1):")
p = pd.read_csv('ROUND_2/prices_round_2_day_-1.csv', sep=';')
pep = p[p['product'] == 'INTARIAN_PEPPER_ROOT'].sort_values('timestamp').reset_index(drop=True)
pos = 0
LIM = 80
cash = 0
SLOPE = 0.001
pi = None
for i, row in pep.head(50).iterrows():
    ts = row['timestamp']
    bb = row['bid_price_1']
    ba = row['ask_price_1']
    if pd.notna(bb) and pd.notna(ba):
        mid = (bb + ba) / 2
    elif pd.notna(bb):
        mid = bb + 6
    else:
        mid = ba - 6
    intercept = mid - SLOPE * ts
    pi = intercept if pi is None else 0.05 * intercept + 0.95 * pi
    fv = pi + SLOPE * ts
    # Buy any ask <= fv+15
    if pd.notna(ba) and pos < LIM:
        av = int(row['ask_volume_1'])
        q = min(av, LIM - pos)
        if ba <= fv + 15:
            pos += q
            cash -= ba * q
            print(f'  ts={ts:5.0f} mid={mid:.1f} fv={fv:.2f} bought {q}@{ba:.0f} pos={pos}')
    if pos == LIM:
        break
end_mid = pep.iloc[-1]['mid_price']
print(f'\nAt end of day -1 mid={end_mid}, mtm on pos={pos} = {pos * end_mid + cash:.0f}')
