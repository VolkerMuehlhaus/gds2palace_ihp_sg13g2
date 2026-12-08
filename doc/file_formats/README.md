# File formats of the workflow

The tools around gds2palace pass data to each other in files: the KLayout EM Export plug-in (klayout_em_export)
exports a layout region, setupEM or setupThermal set up the model, gds2palace builds it, and the results come back
to the plug-in's circuit tools. This folder describes the files that these tools share, beyond GDSII and the
stackup XML.

| Document | Files |
| --- | --- |
| [simcfg.md](simcfg.md) | `<name>.simcfg`: settings and ports of an EM model (setupEM), including the `pieces` section of a split region |
| [thermal_model_files.md](thermal_model_files.md) | `<name>.tsimcfg` (setupThermal), the thermal map `<gds stem>_thermalmap.json`, `thermal_sources.json`, `thermal_sources.dat`, the device data `thermal_data/<technology>.json`, `<model>_temperatures.csv` |
| [portmap.md](portmap.md) | `<name>_portmap.json`: exported ports to layout ports and device terminals |
| [layout_markup.md](layout_markup.md) | Conventions inside the GDS: port layers 201..299 and their properties, `REF_FOR_TRANSISTOR`, thermal markers, the EM region 800/0, the fill factor property of merged vias, datatypes |

Described elsewhere:

- The stackup XML: [XML_stackup_format.md](../XML_stackup_format/XML_stackup_format.md).
- The model script and its `settings`: [AGENTS.md](../../AGENTS.md) and the user's guide.
- The solver files that gds2palace writes (`config.json`, `case.sif`, `port_information.json`): Palace's and
  Elmer's own documentation, and [ARCHITECTURE.md](../ARCHITECTURE.md).

## Who writes and who reads

| File | Written by | Read by |
| --- | --- | --- |
| `<name>.simcfg` | klayout_em_export, EMStudio, setupEM | setupEM, klayout_em_export (re-export, Import Pieces), EMStudio (re-export) |
| `<name>_portmap.json` | klayout_em_export, EMStudio | klayout_em_export (SPICE wrapper, Import Pieces) |
| `<name>.tsimcfg` | klayout_em_export, setupThermal, gds2palace (powers) | setupThermal, klayout_em_export, gds2palace |
| `<gds stem>_thermalmap.json` | klayout_em_export | gds2palace, setupThermal, klayout_em_export |
| `thermal_sources.json`, `thermal_sources.dat` | gds2palace, Elmer | gds2palace results command |
| `thermal_data/<technology>.json` | gds2palace developers | gds2palace, setupThermal |
| `<model>_temperatures.csv` | gds2palace results command (also through setupThermal) | users, circuit simulators |
| GDS markup | the designer, klayout_em_export, EMStudio, gds_prepare_for_EM | gds2palace, gds2openEMS, klayout_em_export, EMStudio |

## Rules for all files

- The files are UTF-8 JSON (except the CSV and Elmer's own files). Each has a format number: `data_format`, the
  string `"1.0"`, in the `.simcfg` and `.tsimcfg`; `format`, an integer, in the newer files.
- **Readers ignore keys they don't know.** A writer may add keys at any time, without a new format number.
- **A writer raises the format number only when an old reader would compute something wrong** from the new file,
  e.g. when a key changes its meaning or unit. Adding a key never needs it.
- **A reader refuses a file with a higher format number than it knows**, with a message that names the file, its
  format number and the newest one the reader knows. It never guesses.
- A reader that rewrites a file keeps the keys it doesn't know.
- Paths inside a file are relative to that file's folder, unless they are absolute.

Not every reader follows these rules yet: each document lists its gaps at the end. Fix a gap before the format it
concerns changes.
