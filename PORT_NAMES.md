# Verified PT9 Port Names

All port names below were empirically tested against **Cisco Packet Tracer 9.0.0.0810**.  
A file containing a cable with an incorrect port name is **silently rejected** ("not compatible with this version").

## Port Name Table

| ENGINE TYPE | Physical device | Port names | Notes |
|---|---|---|---|
| `Router` | PT8200 | `GigabitEthernet0/0/0` `GigabitEthernet0/0/1` `GigabitEthernet0/0/2` `GigabitEthernet0/0/3` | IOS XE; 4 ports |
| `Switch` | 2960-24TT | `FastEthernet0/1` … `FastEthernet0/24` `GigabitEthernet0/1` `GigabitEthernet0/2` | IOS 15.0; 24 Fa + 2 Gi |
| `Pc` | PC-PT | `FastEthernet0` | 1 port |
| `Laptop` | Laptop-PT | `FastEthernet0` | 1 port |
| `Server` | Server-PT | `FastEthernet0` | 1 port |
| `ISA` | ISA-3000 | `GigabitEthernet1/1` `GigabitEthernet1/2` | **1/x numbering, NOT 0/x** |
| `NetworkController` | WLC | `GigabitEthernet0` `GigabitEthernet1` | No slash-slash format |
| `WirelessEndDevice` | AP | `Wireless0` | Radio interface |
| `MCUComponent` | IoT MCU | `Wireless0` | Wireless-only device |
| `Cloud` | Cloud-PT-Empty | `Port0` | Connect manually in PT9 |
| `DslModem` | DSL Modem | `Port0` `Ethernet0` | |
| `CableModem` | Cable Modem | `Port0` `Ethernet0` | |

## Failures That Will Break the Whole File

These were tested and **break PT9 file loading**:

| Device | Wrong port name | Correct port name |
|---|---|---|
| ISA | `GigabitEthernet0/0` | `GigabitEthernet1/1` |
| ISA | `GigabitEthernet0/1` | `GigabitEthernet1/1` or `GigabitEthernet1/2` |
| ISA | `GigabitEthernet1/0` | `GigabitEthernet1/1` |
| WLC | `GigabitEthernet0/0` | `GigabitEthernet0` |
| WirelessEndDevice | `FastEthernet0` | `Wireless0` |
| MCUComponent | `FastEthernet0` | `Wireless0` |
| MCUComponent | `Ethernet0` | `Wireless0` |

## IOS Interface Names in RUNNINGCONFIG

The interface names inside RUNNINGCONFIG must match port names:

```
# Router (IOS XE)
interface GigabitEthernet0/0/0

# Switch (IOS 15.0 / 2960)
interface FastEthernet0/1
interface GigabitEthernet0/1

# ISA-3000 (simulated ASA)
interface GigabitEthernet1/1
interface GigabitEthernet1/2
```

## How Port Names Were Discovered

1. Cloned `ENGINE` from `labs/components.xml` (native PT9 device templates)
2. Inspected `PORT` element `TYPE` fields:
   - `eCopperGigabitEthernet` = GigabitEthernet
   - `eHostWirelessG` = Wireless0 (WED radio)
   - `eHostWirelessN` = Wireless0 (MCU radio)
   - `eBluetooth` = Bluetooth port (not connectable via copper)
3. Generated 2-device minimal `.pkt` files with different port name guesses
4. Opened each in PT9 and recorded which opened (✓) and which failed (✗)
5. First file that opened for each device type = correct port name

## Untested Device Types

These devices exist in `components.xml` but have not been link-tested:

- `Printer` — likely `FastEthernet0`
- `IpPhone` — likely `FastEthernet0` + `Phone0`
- `TabletPC` / `Pda` — wireless-only, likely `Wireless0`
- `SBC` — single-board computer, Ethernet or Wireless
- `PLC` — programmable logic controller
- `CyberObserver`, `DataHistorian`, `MerakiServer` — management devices
