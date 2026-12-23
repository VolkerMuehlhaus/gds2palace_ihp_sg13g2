"""Temperature unit of thermal conductivity tables (stackup reader 1.12.0, schemaVersion 4.0).

<Table TemperatureUnit="C"> gives its point temperatures in degC; without TemperatureUnit (or with "K") they are in
kelvin, so tables written before the attribute existed keep their meaning. The reader converts to kelvin, so Elmer
and every other user of thermal_table.points get the same numbers for the same table in either unit.

    python -m pytest tests/test_table_temperature_unit.py
"""
import pytest

from gds2palace import stackup_reader
from gds2palace.util_simulation_setup import _elmer_heat_conductivity

# one test curve, in kelvin and in degC (298.15 K = 25 degC); only the conversion matters, not the values
KELVIN = '<Point Temperature="298.15" Value="83.01" /><Point Temperature="400" Value="60" />'
CELSIUS = '<Point Temperature="25" Value="83.01" /><Point Temperature="126.85" Value="60" />'


def read_material(tmp_path, table_attributes, points):
    xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<Stackup schemaVersion="4.0">
  <Tables>
    <Table Name="k_Si" {table_attributes}>{points}</Table>
  </Tables>
  <Materials>
    <Material Name="Si" Type="Semiconductor" Permittivity="11.9" ThermalConductivityTable="k_Si" />
  </Materials>
  <ELayers LengthUnit="um">
    <Dielectrics><Dielectric Name="D" Material="Si" Thickness="10" /></Dielectrics>
    <Layers></Layers>
  </ELayers>
</Stackup>'''
    path = tmp_path / 'stackup.xml'
    path.write_text(xml, encoding='utf-8')
    materials, _, _ = stackup_reader.read_substrate(str(path))
    return materials.get_by_name('Si')


def test_without_unit_the_points_are_kelvin(tmp_path):
    table = read_material(tmp_path, '', KELVIN).thermaltable
    assert table.temperature_unit == "K"
    assert table.points == [(298.15, 83.01), (400.0, 60.0)]


@pytest.mark.parametrize("unit", ["C", "c"])
def test_celsius_points_are_converted_to_kelvin(tmp_path, unit):
    table = read_material(tmp_path, f'TemperatureUnit="{unit}"', CELSIUS).thermaltable
    assert table.temperature_unit == "C"
    assert [T for T, _ in table.points] == pytest.approx([298.15, 400.0])


def test_explicit_kelvin(tmp_path):
    assert read_material(tmp_path, 'TemperatureUnit="K"', KELVIN).thermaltable.points == [(298.15, 83.01), (400.0, 60.0)]


def test_elmer_gets_the_same_table_in_either_unit(tmp_path):
    kelvin = _elmer_heat_conductivity(read_material(tmp_path, '', KELVIN))
    celsius = _elmer_heat_conductivity(read_material(tmp_path, 'TemperatureUnit="C"', CELSIUS))
    assert kelvin == celsius
    assert "298.15 83.01" in kelvin[0]


def test_unknown_unit_stops(tmp_path, capsys):
    with pytest.raises(SystemExit):
        read_material(tmp_path, 'TemperatureUnit="F"', CELSIUS)
    assert 'TemperatureUnit="F"' in capsys.readouterr().out


def test_the_attribute_is_known(tmp_path, capsys):
    read_material(tmp_path, 'TemperatureUnit="C"', CELSIUS)
    assert "not known" not in capsys.readouterr().out
