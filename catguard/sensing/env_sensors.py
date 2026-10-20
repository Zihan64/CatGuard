"""Environment readings from whichever sensors a node has.

Node A: Sense HAT (light via the colour sensor on v2, T/RH/P) + ENS160/AHT21 (AQI, TVOC, eCO2, T/RH).
Node B: BME280 (T/RH/P); light level comes from camera exposure instead.

All readings are returned as one dict so the rest of the code does not care which node it runs on.
Note: Sense HAT temperature is biased by CPU heat; prefer AHT21 / BME280 for room temperature.
"""


class EnvSensors:
    def __init__(self, cfg):
        self.cfg = cfg
        self._sense = None
        self._ens160 = None
        self._aht = None
        self._bme = None

    def start(self) -> None:
        raise NotImplementedError("TODO: init only the sensors enabled in cfg.sensors")

    def read(self) -> dict:
        """Keys: temp_c, rh, pressure_hpa, lux (Node A), aqi, tvoc_ppb, eco2_ppm (Node A)."""
        raise NotImplementedError
