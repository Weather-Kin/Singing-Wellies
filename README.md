# Singing Wellies Project

This is the code and wiring diagram for the singing wellies project. The device (a Rapberry Pi Pico with BME280 Temperature, Pressure and Humidity sensor and a speaker(using PWM Audio)) tries to predict the weather based on its atmopheric data observed over time, and when triggeded by pressing a button, selects and plays a number of tracks related to its predicated weather category. See code for details of the algorithm.

# Setup

Copy the content of src (not including src itself) to the circuitpython drive letter on your computer that appears when you connect a Raspberry Pi Pico (running circuitpython)

* Make sure to flash the circuit python u2f file onto any new Pi Pico boards before using this code (power on holding the bootsel button) and copy the u2f file over the existing one in the removeable drive that appears. After the pico reboots, copy the code onto the removeable drive as normal. Code should run automatically.

# Audio

## Audio format

Audio tracks should be mono 22khz 64kpbs mp3

You can convert them with Audacity (a free audio editing program). 
Record your track in Audacity or open an existing track, select the track then from the 'Tracks' menu select 'Mix'->'Mix Stereo Down to Mono'. 
Next change the sample rate to 22khz in the Project Rate (Hz) setting. Select '22050'.
Then export your track as an mp3 from 'File'->'Export'->'Export as MP3'. In the dialog that appears, give the file a name and select 'Bit Rate Mode' 'Constant' and change 'Quality' to '64 kbps, and then click 'Save'.
Your track is ready to copy to the pico.

## Adding a new track

Copy the mp3 onto the removealble drive that appears when you connect the pico to your computer.
Then edit the track_list.py file and add the new file name in quotes, separating each by a comma (no comma needed after the last track).

For example, if you wanted to add the track called "rain.mp3", you first copy the file to the pico, then edit track_list.py (also on the pico) adding the new track name to the list. e.g.

track_list = ["singingintherain22khz64kpsmono.mp3", "rain.mp3"]

Repeat this for as many tracks as you want as long as they all fit on the pico (~1MB or ~2mins)

There are 4 categories of weather in track_lists. Each category references a track list for that category and that track list contains the tracks for that category.

# License
Copywright Alice Stevens 2023/2025
Software licenced under the MIT licence 
Hardware licenced under the CERN OSH-P licence

