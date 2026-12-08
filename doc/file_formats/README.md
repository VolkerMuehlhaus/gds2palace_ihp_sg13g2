# File formats of the workflow

Several programs work together to turn a layout into an EM or thermal simulation:

1. The KLayout plug-in klayout_em_export (or EMStudio) cuts a region out of the layout and writes it as a GDS file.
2. setupEM or setupThermal opens that file, lets the user check the settings, and writes a gds2palace model script.
3. gds2palace builds the model, and Palace or Elmer solves it.
4. The results go back to the user, and for EM models to the plug-in's circuit tools.

The programs pass information to each other in small files next to the layout, and in conventions inside the GDS
file itself. This folder describes these files and conventions. The stackup XML file has documents of its own,
listed below under "The stackup XML file".

## The documents

| Document | Describes |
| --- | --- |
| [simcfg.md](simcfg.md) | The `.simcfg` file: the settings and ports of an EM model, as setupEM saves them. |
| [thermal_model_files.md](thermal_model_files.md) | The files of a thermal model: the `.tsimcfg` file of setupThermal, the thermal map that names the device behind each heat source, and the files with the computed device temperatures. |
| [portmap.md](portmap.md) | The port map `<name>_portmap.json`: how the ports of an exported region relate to the ports and devices of the layout. |
| [layout_markup.md](layout_markup.md) | Conventions inside the GDS file: port layers, the EM region box, heat source markers, and GDS properties. |

## The stackup XML file

The stackup XML file describes the layers of the technology and their materials. Every model needs one. It has its
own documents:

| Document | Describes |
| --- | --- |
| [XML_stackup_format.md](../XML_stackup_format/XML_stackup_format.md) | The format: layers, materials, dielectrics, variables. |
| [derived_layers.md](../XML_stackup_format/derived_layers.md) | Layers computed from other layers, such as resistors. |
| [evolution_of_stackup_file_format.md](../XML_stackup_format/evolution_of_stackup_file_format.md) | How the format changed from one schema version to the next. |
| [stackup_reader.md](../XML_stackup_format/stackup_reader.md) | The Python code that reads and writes stackup files, for programmers. |
| [XML_stackup_format_examples](../../more_examples/XML_stackup_format_examples/) | A tutorial with one example file per schema version. |
| [XML_stackup/README.md](../../XML_stackup/README.md) | Which of the supplied stackup files to use. |

## Which program writes and reads which file

| File | Written by | Read by |
| --- | --- | --- |
| `<name>.simcfg` | klayout_em_export, EMStudio, setupEM | setupEM, klayout_em_export, EMStudio |
| `<name>_portmap.json` | klayout_em_export, EMStudio | klayout_em_export (SPICE wrapper, Import Pieces) |
| `<name>.tsimcfg` | klayout_em_export, setupThermal, gds2palace (powers) | setupThermal, klayout_em_export, gds2palace |
| `<gds name>_thermalmap.json` | klayout_em_export | gds2palace, setupThermal, klayout_em_export |
| `thermal_sources.json`, `thermal_sources.dat` | gds2palace and Elmer, during the run | gds2palace, when it computes the device temperatures |
| `thermal_data/<technology>.json` | gds2palace developers | gds2palace, setupThermal |
| `<model>_temperatures.csv` | gds2palace (also when setupThermal shows the results) | users, circuit simulators |
| conventions inside the GDS | the designer, klayout_em_export, EMStudio, gds_prepare_for_EM | gds2palace, gds2openEMS, klayout_em_export, EMStudio |

## Rules for all files

These rules let the programs be updated one at a time without breaking each other.

All files are JSON in UTF-8, except the CSV file and the files that Elmer writes. Each JSON file has a format
number. The older `.simcfg` and `.tsimcfg` files call it `data_format` and hold the string `"1.0"`. The newer files
call it `format` and hold an integer.

A program that reads a file ignores keys it does not know. This means a program may add a new key at any time,
without changing the format number.

The format number goes up only when an older reader would get a wrong result from the new file. That is the case
when a key changes its meaning or its unit. Adding a key is never a reason.

A program that finds a format number higher than the one it knows stops and says so. The message names the file,
the number in the file, and the highest number the program knows. The program does not try to read the file
anyway.

A program that reads a file, changes it and writes it back keeps the keys it does not know.

A path inside a file is relative to the folder of that file, unless it is an absolute path.

Not every program follows these rules yet. Each document ends with a list of the places where the programs do
not, under "Known problems". Such a problem should be fixed before the format concerned changes.
