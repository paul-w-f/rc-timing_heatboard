# RC Timing Heat Board

`heatboard_web.py` reads race data from an RC Timing serial connection (RIDE mode) or generates demo data, then displays a live heat board in a web browser or OBS Browser Source.

## Requirements
- Python installed and available as `python`.
- For serial hardware mode only: `pyserial`. Demo mode uses Python's standard library and does not require `pyserial`.
- A method for the Python script to receive the serial data. There are three options:
  - Connect PC1 running RC-Timing to PC2 displaying the heat board using USB serial interfaces and a crossover cable.
  - Use two USB serial interfaces on one PC: one as an output from RC-Timing and the other as an input for the Python script. Connect them with a crossover (null-modem) cable.
  - Install com0com to create a virtual COM port pair. The Python script cannot directly open the COM port that RC-Timing is using. In my testing, version 2.2.2.0 seems to be the only version that works with Windows 11; newer versions not only fail to work but prevent the older version from working unless you roll back to a restore point.
    - Install com0com, open "Setup", and create a virtual COM port pair (such as COM1 and COM2; note that RC-Timing only supports COM1–COM9).
    - Output serial data from RC-Timing to one COM port, and use the paired port as the script's input.

To install the serial dependency when using hardware:

```powershell
python -m pip install pyserial
```

## Run in demo mode

From this folder, run:

```powershell
python heatboard_web.py --demo
```

Open [http://localhost:8000](http://localhost:8000) in a browser or OBS Browser Source. The server listens on port 8000 by default.

## Run with a serial device

Install `pyserial`, connect the timing device, and start the reader with its serial port:

```powershell
python heatboard_web.py --port COM6
```

Replace `COM6` with the port assigned to your device (for example, `COM2`). The included `heatboard.bat` launcher uses `COM2`; edit its `--port` value to select a different port, or run the Python command directly.

The web page is available at [http://localhost:8000](http://localhost:8000) by default. Use `--http-port` to choose a different web-server port.

## Host setting and network access

By default, `--host` is `127.0.0.1`, which makes the page available only on the PC running the script. A browser or OBS Browser Source on that same PC can open `http://localhost:8000`.

To allow other devices on your network to connect, bind the server to all network interfaces with `--host 0.0.0.0`:

```powershell
python heatboard_web.py --port COM6 --host 0.0.0.0 --http-port 8000
```

On another device, open the heat board PC's LAN IP address and HTTP port, for example `http://192.168.1.25:8000` (replace the address with the heat board PC's actual LAN IP). Do not use `localhost` on the other device; that refers to the other device itself.

The server uses plain HTTP and has no authentication or encryption. Only expose it on a trusted LAN.

## Driver columns

By default, the heat board adapts to the number of cars in the incoming race data, showing between 4 and 8 columns. It uses 4 columns for 4 or fewer cars, the car count for 5–7 cars, and 8 columns for 8 or more cars. To set a fixed column count instead, add `?rows=N` to the page URL, such as `http://localhost:8000/?rows=6`.
