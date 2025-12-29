# Imports for main loop
import time
import board
import busio
import asyncio
import countio
import random

# from adafruit_bme280 import basic as ada_bme280
# import adafruit_bmp280
# Import library for BME680 i2c sensor (temp, humidity, pressure & air quality)
import adafruit_bme680

# Imports for playing audio function
import audiomp3
import audiopwmio

# Imports for button
from digitalio import DigitalInOut, Direction, Pull

# Track list import
from track_list import track_lists

# SD Card imports
import storage
import sdcardio

# How do we detect rain? We monitor the pressure over a given time period and if it changes outside of a given range, we might expect rain.
# A change between 3 and 6 over 3 hrs - bad weather likely
# A change over 6 in 3hrs - really bad weather likey.
# A change between 3 and 6 over 6 hrs - probably only windy? So we don't really care about this. Should just look at 3hrs worth of data

# User configuration
change_detection_period_hrs = 3  # The number of hours to observe change (e.g. Difference between two samples, this far apart)
pressure_change_threshold = 1  # 3  # The pressure difference threshold that when observed within the detection period suggests bad weather (note: This can vary from one location to another. Need to know local expected rates of change.)
number_of_samples = 180  # Normally we only need to capture two pressure values (the first and then the second 3hrs later). For debugging purposes we can set this to a higher number (e.g. 1000) so we can monitor program execution and pressure readings. Note: Observed change is still between the newest and the oldest samples.

# Hardware configuration (which pins are connected to what)
i2c0_sda = board.GP16
i2c0_scl = board.GP17
audio_gpio_output_pin = board.GP2
button_pin = board.GP9
sd_cs = board.GP13
spi_clk = board.GP10
spi_mosi = board.GP11
spi_miso = board.GP12

# Device setup
spi = busio.SPI(spi_clk, spi_mosi, spi_miso)  # Configure SPI 1

i2c0 = busio.I2C(scl=i2c0_scl, sda=i2c0_sda)  # Configure an I2C device
bme680 = adafruit_bme680.Adafruit_BME680_I2C(i2c0)  # Configure a BME680 sensor

# SD Card setup
sdcard = sdcardio.SDCard(spi, sd_cs)
# # storage.VfsFat.mkfs(sdcard)  # If the card gives a "No such device" error you can try formatting it with this
vfs = storage.VfsFat(sdcard)
storage.mount(vfs, '/sd')

# Audio setup
audio_player = audiopwmio.PWMAudioOut(audio_gpio_output_pin)
# audio_decoder = audiomp3.MP3Decoder(open("singingintherain22khz64kpsmono.mp3", "rb"))
current_track = 0

# Default weather category and its score
current_category = "fair"
current_category_score = 1

# program mode flag (When true, play a sample at random every few minutes)
program_mode = False
# program mode min delay
program_mode_min_delay = 60 * 3   # 3 mins (5 tracks ~15mins)
program_mode_max_delay = 60 * 4   # 4 mins (5 tracks ~20mins)

# Data Class for sensor values
class SensorData:
    def __init__(self, temperature, pressure, humidity):
        self.temperature = temperature
        self.pressure = pressure
        self.humidity = humidity

# Data Class for console output colours
class Colour:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    ORANGE = '\033[93m'
    RED = '\033[91m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'
    UNSET = '\033[0m'

def get_next_track(category, random_track=False):
    # Function to pick the next track in the track list
    # Returns the next track in the list looping over the list forever
    # If random_track=True, this function returns a random selection from the track_list
    global current_track
    global current_category

    # Check if the weather category has changed. If it has, reset the current track back to the first track
    if category != current_category:
        current_category = category
        current_track = 0

    if not random_track:
        track = track_lists[category][current_track]
        current_track = current_track + 1 if current_track + 1 < len(track_lists[category]) else 0
        return track
    else:
        return random.choice(track_lists[category])

# Program global variables
values = []  # The array to store our samples
rates_of_change = []  # An array to store the rate of changes calculated so far

# Calculated variables
time_between_samples = (
    60 * 60 * change_detection_period_hrs
) / number_of_samples  # 6hrs/number of samples = the number of seconds between reading pressure sensor


def get_pressure():
    # Read the sensor and return the presure value in hPa (Hectopascals)
    # Sensor range = 300 - 1100
    initial_reading = bme680.pressure
    time.sleep(1)
    while not abs(bme680.pressure - initial_reading) < 10:
        print("Pressure reading unstable, waiting for sensor to stabilize")
        initial_reading = bme680.pressure
        time.sleep(1)
    return bme680.pressure 


def get_temperature():
    # Read the sensor and return the temperature value in C
    # Sensor range = -40 - 85
    initial_reading = bme680.temperature
    time.sleep(1)
    while not abs(bme680.temperature - initial_reading) < 10:
        print("Temperature reading unstable, waiting for sensor to stabilize")
        initial_reading = bme680.temperature
        time.sleep(1)
    return bme680.temperature


def get_humdity():
    # Read the sensor and return the temperature value in C
    # Sensor range = -40 - 85
    initial_reading = bme680.humidity
    time.sleep(1)
    while not abs(bme680.humidity - initial_reading) < 10:
        print("Humidity reading unstable, waiting for sensor to stabilize")
        initial_reading = bme680.humidity
        time.sleep(1)
    return bme680.humidity


def store_values(values, value):
    # Add 'value' to the end of the 'values' list removing the oldest value if list is longer than the specified length
    # Reuturns a new list.
    if len(values) < number_of_samples:
        values.append(value)
    else:
        values.pop(0)  # Remove first item in list (i.e. the oldest)
        values.append(value)  # And add the latest value to the end of the list
    # print(values)
    return values

def print_content_of_weather_data_class(d):
    print([f"{row.pressure}, {row.temperature}, {row.humidity}" for row in d])

def calculate_rate_of_change(vals):
    # print("Passed in sensor values")
    # print_content_of_weather_data_class(vals)
    
    # Calculate the rate of change (difference between the newest and the oldest)
    # Returns the rate of change for each value (temperature, humdity & pressure)
    # A negative value shows a decrease in pressure
    # A positive value shows an increase in pressure
    def _calc_rates_of_change():
        return SensorData(
        temperature=vals[len(vals) - 1].temperature - vals[0].temperature,
        pressure=vals[len(vals) - 1].pressure - vals[0].pressure,
        humidity=vals[len(vals) - 1].humidity - vals[0].humidity)

    _rates_of_change = _calc_rates_of_change()

    time_span = len(vals) * time_between_samples

    def _roc_to_display(t, r):
        roc_to_display = 0
        if (t / 3600) < 1:
            rate = "less than an hour"
            roc_to_display = r
        elif (t / 3600) >= 1 and (t / 3600) < 2:
            rate = "H"
            roc_to_display = r
        elif (t / 3600) >= 2 and (t / 3600) < 3:
            rate = "H"
            roc_to_display = r / 2
        else:
            rate = "H"
            roc_to_display = r / 3
        return roc_to_display, rate

    def _state_of_change(r,t):
        if r < t and r > -t:
            return "holding steady"
        elif r > t:
            return "increasing"
        elif r < -t:
            return "decreasing"

    def _pressure_state_of_change(r):
        return f"Pressure { _state_of_change(r,3)}"

    def _temperature_state_of_change(r):
        return f"Temperature { _state_of_change(r,3)}"

    def _humidity_state_of_change(r):
        return f"Humidity { _state_of_change(r,3)}"


    pressure_roc_to_display, rate = _roc_to_display(time_span, _rates_of_change.pressure)
    print(
        f"{Colour.ORANGE}Rate of change: ({_pressure_state_of_change(_rates_of_change.pressure)}){Colour.UNSET} {pressure_roc_to_display}hPa/{rate}. Raw value: {_rates_of_change.pressure}. Measured pressure: {vals[len(vals)-1].pressure}"
    )
    temperature_roc_to_display, rate = _roc_to_display(time_span, _rates_of_change.temperature)
    print(
        f"{Colour.ORANGE}Rate of change: ({_temperature_state_of_change(_rates_of_change.temperature)}){Colour.UNSET} {temperature_roc_to_display}C/{rate}. Raw value: {_rates_of_change.temperature}. Measured temperature: {vals[len(vals)-1].temperature}"
    )
    humidity_roc_to_display, rate = _roc_to_display(time_span, _rates_of_change.humidity)
    print(
        f"{Colour.ORANGE}Rate of change: ({_humidity_state_of_change(_rates_of_change.humidity)}){Colour.UNSET} {humidity_roc_to_display}%/{rate}. Raw value: {_rates_of_change.humidity}. Measured humidity: {vals[len(vals)-1].humidity}"
    )

    return _rates_of_change


def show_change_in_set(values):
    # Compare the oldest value in the list against all others and show the biggest and smallest change.
    # Not used for any calculation, but provides useful user feedback.
    print(f"Highest change in set: {max(value.pressure for value in values)}hPa {max(value.temperature for value in values)}C {max(value.humidity for value in values)}% (Humidity)")
    print(f"Lowest change in set: {min(value.pressure for value in values)}hPa {min(value.temperature for value in values)}C {min(value.humidity for value in values)}% (Humidity)")


def predict_rain(roc, target=-3):
    # Check if we are likey to see rain based on the rate of change.
    # Takes the following values:
    # roc: Rate of Change (integer)
    # target: The change target (integer). Default=-3. Note: A negative change of 3 (falling pressure over 3hrs means rain likely)
    if roc.pressure <= target:
        return True
    else:
        return False

def predict_weather_category(values, roc):
    temperature = values[-1].temperature
    humidity = values[-1].humidity
    pressure = values[-1].pressure
    temperature_rate = roc[-1].temperature
    pressure_rate = roc[-1].pressure
    humidity_rate = roc[-1].humidity

    weather_categories = {
        "good": {"temperature_range": (20, 40), "humidity_range": (30, 60), "pressure_range": (1022, 1030), 
                "temperature_rate_range": (-0.5, 0.5), "pressure_rate_range": (-0.5, 1.5),
                "humidity_rate_range": (-5, 5)},
        "fair": {"temperature_range": (18, 25), "humidity_range": (20, 80), "pressure_range": (1009, 1022),
                "temperature_rate_range": (-1, 1), "pressure_rate_range": (-1, 1),
                "humidity_rate_range": (-10, 10)},
        "changeable": {"temperature_range": (0, 25), "humidity_range": (0, 100), 
                    "pressure_range": (995, 1010), "temperature_rate_range": (-3, 3),
                    "pressure_rate_range": (-1.5, 1.5), "humidity_rate_range": (-20, 20)},
        "bad": {"temperature_range": (-10, 15), "humidity_range": (80, 100), "pressure_range": (970, 1000), 
                "temperature_rate_range": (-2, 2), "pressure_rate_range": (-3, 0),
                "humidity_rate_range": (-10, 10)}
    }

    category = "changeable"
    max_score = 100

    # V3 Algorithm (Linear scaling score based on how far away from median of range)
    def _calc_score_linear(value, range_start, range_end):
        median = (range_start + range_end) / 2
        max_deviation = (range_end - range_start) / 2
        actual_deviation = abs(value - median)
        normalized_value = actual_deviation / max_deviation
        return abs(normalized_value)

    def _calc_score(key, value):
        return _calc_score_linear(value, ranges[key][0], ranges[key][1])
    
    for cat, ranges in weather_categories.items():
        temperature_score = _calc_score("temperature_range", temperature)
        humidity_score = _calc_score("humidity_range", humidity)
        pressure_score = _calc_score("pressure_range", pressure)
        temperature_rate_score = _calc_score("temperature_rate_range", temperature_rate)
        humidity_rate_score = _calc_score("humidity_rate_range", humidity_rate)
        pressure_rate_score = _calc_score("pressure_rate_range", pressure_rate)
                
        # Calculate the overall confidence score for this category based on the average of individual scores
        score = (temperature_score + humidity_score + pressure_score + temperature_rate_score + pressure_rate_score + humidity_rate_score) / 6
        print(f"Category: {cat}, temp_score: {temperature_score}, humidity_score: {humidity_score}, pressure_score: {pressure_score}, temp_rate_score: {temperature_rate_score}, pressure_rate_score: {pressure_rate_score}, humidity_rate_score: {humidity_rate_score}, overall score: {score}")
        if score < max_score:
            category = cat
            max_score = score

    return (category, max_score)


def play_sample(category):
    # Plays next tune in playlist. 
    track = get_next_track(category)  # Add True in the brackets to make track selection random
    track = "/sd/" + track
    print(f"Playing {category}{track}")
    audio_decoder = audiomp3.MP3Decoder(open(track, "rb"))
    audio_player.play(audio_decoder)
    while audio_player.playing:
        pass
    print("Finished playing")


def play_intro(category):
    # Plays appropriate into when program is triggered. 
    track = f"/sd/intro_{category}.mp3"
    print(f"Playing intro {track}")
    audio_decoder = audiomp3.MP3Decoder(open(track, "rb"))
    audio_player.play(audio_decoder)
    while audio_player.playing:
        pass
    print("Finished playing")

def play_outro():
    # Plays appropriate into when program is ended. 
    track = f"/sd/outro.mp3"
    print(f"Playing intro {track}")
    audio_decoder = audiomp3.MP3Decoder(open(track, "rb"))
    audio_player.play(audio_decoder)
    while audio_player.playing:
        pass
    print("Finished playing")

def format_time(secs):
    # Takes seconds and returns a string of hh:mm:ss
    minutes, seconds = divmod(secs, 60)
    # print(f"Got {secs} secs, which gives us {minutes} mins and {seconds} secs")
    if minutes > 59:
        old_mins = minutes
        hours, minutes = divmod(minutes, 60)
        # print(f"Got {old_mins} mins which gives us {hours} hrs and {minutes} mins")
    else:
        hours = 0
    return f"{round(hours)}:{round(minutes):02d}:{round(seconds):02d}"


def test_format_time():
    # Test the time formatting helper function (no default time lib helpers built into circuit python :( )
    print(f"Testing format_time() function")
    assert format_time(59) == "0:00:59"
    assert format_time(60) == "0:01:00"
    assert format_time(61) == "0:01:01"
    assert format_time(3599) == "0:59:59"
    assert format_time(3600) == "1:00:00"
    assert format_time(3601) == "1:00:01"
    assert format_time(3660) == "1:01:00"
    assert format_time(3661) == "1:01:01"
    assert format_time(10799) == "2:59:59"
    assert format_time(10800) == "3:00:00"
    assert format_time(10801) == "3:00:01"
    assert format_time(10860) == "3:01:00"


test_format_time()  # Do the tests


async def do_weather_stuff(values, rates_of_change):
    while True:
        print("Running weather task (getting and storing sensor data, calculating rates of change, determining weather category)")
        global current_category
        global current_category_score
        # Get sensor data
        pressure = get_pressure()
        # Seems like the BME680 takes a while to give good data so we retry here until the returned value is slightly more
        # than the lowest value we get on startup. Tried to handle it better in the calculate_rate_of_change function but 
        # it was taking too much time and I couldn't find out why the old rate of change was being persisted. So this is 
        # possibly a rudimentary hack but works well enough for now.
        while pressure < 662.0:
            pressure = get_pressure()
            time.sleep(1)

        temperature = get_temperature()
        humdity = get_humdity()

        # Store sensor data
        values = store_values(values, SensorData(temperature=temperature, pressure=pressure, humidity=humdity))
        print(
            f"Number of samples: {len(values)}, time since oldest sample {format_time(len(values)*time_between_samples)}"
        )
        
        # Calculate and store the rate of change
        roc = calculate_rate_of_change(values)
        print(f"Storing calculated rates of change, p {roc.pressure}, t {roc.temperature}, h {roc.humidity}")       
        rates_of_change = store_values(
            rates_of_change, roc
        )

        # Print out the highest and lowest rates of change for our given set of data
        show_change_in_set(rates_of_change)

        # Here we determine what weather category we think we are in based on the data we have
        # We we have 4 main states
        # A typical barometer would have "Very dry", "fair", "changeable", "rain" and "stormy"
        # Our categories here are "good", "fair", "changeable" and "bad"
        (category, confidence) = predict_weather_category(values, rates_of_change)

        # Set the category and score globally
        current_category = category
        current_category_score = confidence

        print(f"{Colour.GREEN}Weather category prediction: {Colour.BOLD}{category}, Confidence score (lower is better): {confidence}{Colour.UNSET}")

        await asyncio.sleep(time_between_samples)


async def button_interupt(pin):
    print("init button task")
    with countio.Counter(pin, edge=countio.Edge.FALL, pull=Pull.UP) as interrupt:
        while True:
            # print("button")
            # This task runs forever
            # if it detects an interupt, it toggles the program_mode flag which triggers the program task.
            # The program task handles playing poems for the current category at random intervals
            if interrupt.count > 1:
                # await asyncio.sleep(0.5)
                global program_mode
                if program_mode:
                    print("Ending program")
                    play_outro()
                else:
                    print("Starting program")
                    play_intro("no_category")
                    # play_intro(current_category)
                program_mode = not program_mode
                # (category, confidence) = predict_weather_category(values, rates_of_change)
                
                interrupt.reset()
            await asyncio.sleep(0.1)


async def program():
    # This is the task that plays samples for the current category (as set by the weather task)
    # It will play each track in the chosen categorys playlist at random intervals between a maximum
    # and a minimum set by program_mode_min/max_delay.
    # The playlist list loop forever until stopped. Maybe we want to only play though once?
    print(
        f"init program mode task, Min delay: {program_mode_min_delay/60} mins, Max delay: {program_mode_max_delay/60} mins"
    )
    while True:
        global program_mode
        while program_mode:
            print("program mode active")
            play_sample(current_category)
            break
        await asyncio.sleep(random.randint(int(program_mode_min_delay), int(program_mode_max_delay)))
        # await asyncio.sleep(5)


async def main():
    # This is the main function that says what tasks to execute
    weather_task = asyncio.create_task(do_weather_stuff(values, rates_of_change))
    button_task = asyncio.create_task(button_interupt(button_pin))
    program_task = asyncio.create_task(program())

    await asyncio.gather(weather_task, button_task, program_task)


print(
    f"Storing {number_of_samples} samples. Time between samples: {time_between_samples} seconds ({change_detection_period_hrs}hrs)"
)
print("Starting tasks now...")
asyncio.run(main())  # This is the function that starts all the async tasks
