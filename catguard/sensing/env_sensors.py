"""Environment readings from whichever sensors a node has.

Node A: Sense HAT (light on v2 boards, T/RH/P) + ENS160/AHT21 (AQI, TVOC, eCO2, T/RH).
Node B: BME280 (T/RH/P); its light level comes from camera brightness instead.

Every sensor is optional. A sensor that is not wired yet is skipped with a warning, so a
node runs with whatever is connected today. Readings come back as one flat dict.
Sense HAT temperature is biased by CPU heat, so AHT21 / BME280 win when present.
"""
import logging
import math
import time

log = logging.getLogger("catguard.env")


class EnvSensors:
    def __init__(self, sense_hat: bool = False, ens160_aht21: bool = False, bme280: bool = False,
                 bme280_address: int = 0x76, mock: bool = False, sense=None):
        self.want = {"sense_hat": sense_hat, "ens160_aht21": ens160_aht21, "bme280": bme280}
        self.bme280_address = bme280_address
        self.mock = mock
        self._sense = sense  # share the SenseHat object with the LED UI when given
        self._ens = self._aht = self._bme = None
        self.active: list[str] = []

    def start(self) -> None:
        if self.mock:
            self.active = ["mock"]
            return
        if self.want["sense_hat"]:
            try:
                if self._sense is None:
                    from sense_hat import SenseHat
                    self._sense = SenseHat()
                self.active.append("sense_hat")
            except Exception as exc:
                log.warning("Sense HAT unavailable: %s", exc)
        if self.want["ens160_aht21"] or self.want["bme280"]:
            try:
                import board
                i2c = board.I2C()
            except Exception as exc:
                log.warning("I2C unavailable: %s", exc)
                i2c = None
            if i2c and self.want["ens160_aht21"]:
                try:
                    import adafruit_ahtx0
                    import adafruit_ens160
                    self._aht = adafruit_ahtx0.AHTx0(i2c)
                    self._ens = adafruit_ens160.ENS160(i2c)
                    self.active.append("ens160_aht21")
                except Exception as exc:
                    log.warning("ENS160/AHT21 not found: %s", exc)
            if i2c and self.want["bme280"]:
                try:
                    from adafruit_bme280 import basic as adafruit_bme280
                    self._bme = adafruit_bme280.Adafruit_BME280_I2C(i2c, address=self.bme280_address)
                    self.active.append("bme280")
                except Exception as exc:
                    log.warning("BME280 not found: %s", exc)
        log.info("Environment sensors active: %s", self.active or "none")

    def read(self) -> dict:
        if self.mock:
            return self._mock()
        out: dict = {"sensors": list(self.active)}
        if self._sense:
            try:
                out["temp_c"] = round(self._sense.get_temperature_from_humidity(), 1)
                out["rh"] = round(self._sense.get_humidity(), 1)
                out["pressure_hpa"] = round(self._sense.get_pressure(), 1)
                out["temp_source"] = "sense_hat (CPU-biased)"
                try:  # colour/light sensor exists on Sense HAT v2 only
                    out["lux"] = int(self._sense.colour.clear)
                except Exception:
                    pass
            except Exception as exc:
                log.warning("Sense HAT read failed: %s", exc)
        if self._aht:
            try:
                out["temp_c"] = round(self._aht.temperature, 1)
                out["rh"] = round(self._aht.relative_humidity, 1)
                out["temp_source"] = "aht21"
                self._ens.temperature_compensation = self._aht.temperature
                self._ens.humidity_compensation = self._aht.relative_humidity
                out["aqi"] = self._ens.AQI
                out["tvoc_ppb"] = self._ens.TVOC
                out["eco2_ppm"] = self._ens.eCO2  # estimated from VOCs, not a true CO2 reading
            except Exception as exc:
                log.warning("ENS160/AHT21 read failed: %s", exc)
        if self._bme:
            try:
                out["temp_c"] = round(self._bme.temperature, 1)
                out["rh"] = round(self._bme.humidity, 1)
                out["pressure_hpa"] = round(self._bme.pressure, 1)
                out["temp_source"] = "bme280"
            except Exception as exc:
                log.warning("BME280 read failed: %s", exc)
        return out

    @staticmethod
    def _mock() -> dict:
        t = time.time()
        return {"sensors": ["mock"], "temp_c": round(22 + math.sin(t / 300), 1),
                "rh": round(40 + 3 * math.sin(t / 500), 1), "pressure_hpa": 972.4,
                "lux": int(120 + 80 * math.sin(t / 120)), "aqi": 1, "tvoc_ppb": 85, "eco2_ppm": 520,
                "temp_source": "mock"}
