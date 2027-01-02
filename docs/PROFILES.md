# Cell profiles (v0.9.0)

A cell profile shows how PackTherm's model of a cell behaves, worked out by running it: the same model the
studies use. It works for any cell: from the library, fitted from your tests, or your own from a datasheet. Where
the model is weak, the profile shows that too.

```bash
packtherm profile M50                       # writes profile_m50.html
packtherm profile my_cell.yaml              # your own cell, with its datasheet values marked
packtherm profile CALB --json -o calb.json  # the data instead of the page
```

On the [site](https://omlettehead22.github.io/PackTherm/), open **Cell profile** under the cell. A library cell's
profile is ready as soon as you open it. For your own cell, choose **Work out the profile**: the in-browser engine
computes it, and may need to start first. The API serves the same data: `GET /cells/{key}/profile`, and
`POST /cells/profile` for your own cell ([API.md](API.md)).

## What a profile holds

| Part | What it is |
|---|---|
| Open-circuit voltage | Against state of charge, midway between the charge and discharge branches. Shown at up to three temperatures, all within the cell's tested range. Circuit cells only: a lumped cell has no voltage. |
| Resistance against temperature | The heat over the current squared (the resistance the heat sees), 10 s and 10 minutes into a 1C discharge from half charge, at a held cell temperature, from −20 to 50 °C. A gap means the voltage limit stopped the current. Points beyond a fitted cell's tested temperatures are marked. For your own cell, the datasheet's DC resistances are marked too. |
| Heat by C-rate and temperature | The mean irreversible heat per cell over half the window (80 to 30 % discharging, 30 to 80 % charging) at −10, 0, 10, 25 and 40 °C, at 0.2C to 3C, up to the datasheet's most. Each value is marked if the voltage limit cut the current early, if it lies beyond the cell's tests, or if the charge map doesn't allow that charge. |
| Reversible heat | dU/dT against state of charge, and what it adds on a 1C discharge at 25 °C. |
| Charge map | The bands of the most charge current by temperature (v0.7.4). |
| Thermal figures | Heat capacity; conductivity across and along the layers; how far the middle sits above the surface per watt, and how quickly that settles. Two cases: a can cooled on its side, or a flat cell cooled on both large faces. Also the same at 1C and 25 °C. |

Every number is the model's, at a held temperature. Nothing in a profile is measured. To see how well the model
matches measurements, read the fit report and [VALIDATION.md](VALIDATION.md).

## What the profiles show

- **The slow losses matter.** Ten minutes into a 1C discharge at 25 °C, every library cell's resistance is 1.5 to
  2.3 times its 10 s value: the M50 34 → 55 mΩ, the CALB 1.6 → 2.5 mΩ, the 280 Ah LFP 0.56 → 1.18 mΩ. A
  datasheet's DC resistance, read over seconds, understates a drive's heat by that much. The lumped model's slow
  branch (v0.6.11) is there for this reason.
- **The 280 Ah LFP at 1C is beyond its tests.** It was fitted at 0.46C. At 1C and 25 °C its model makes 104 W
  (95 before v0.15.1.1), and once settled its middle sits 19 K above its faces, settling in about 20 minutes. v0.9.0 gave 100 W and 48 K:
  that used 0.35 W/m K across the layers, an NMC can's figure. Measured on a 280 Ah LFP cell, it is 0.91 W/m K
  across and 19.4 along the height, with a heat capacity of 1020 J/kg K [Zhang2024], which v0.9.2 uses. The
  heat at 1C is still the model carried past its data: no open test of this cell above 0.5C was found, so it
  stays marked in the profile and in studies.
- **The A123's slow resistance now falls as it warms, nearly.** v0.9.0 found it 33 mΩ at 25 and 30 °C and
  36–37 mΩ at 35–40 °C: fitted one temperature at a time, its middle branch came out larger at 40 °C than at
  25 °C. v0.9.2's fitting makes each resistance fall as the cell warms ([FITTING.md](FITTING.md#resistance-that-falls-as-the-cell-warms-v092)).
  It is now 37 mΩ at 25 °C and 34 mΩ at 30–45 °C, within 3 % from step to step; what is left is the
  state-of-charge factor and the open-circuit curve, not the fitted branches.
