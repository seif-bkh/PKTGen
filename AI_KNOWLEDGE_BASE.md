# PKT Generator V1.0 — AI Knowledge Base

> **Audience:** AI agents tasked with generating Cisco Packet Tracer v9 (`.pkt`) network topologies programmatically.  
> **PT Version:** 9.0.0.0810 (all generated files must declare this exact version)

---

## 1. What Is a `.pkt` File?

A Cisco Packet Tracer `.pkt` file is an **encrypted, compressed XML document**. The encryption is Twofish/EAX with a fixed key embedded in Packet Tracer itself. The tool `pkt_tool.py` (included in this folder) handles both directions:

```bash
# XML → .pkt
python3 pkt_tool.py encode -o output.pkt input.xml

# .pkt → XML (for inspection)
python3 pkt_tool.py decode -o output.xml input.pkt
```

**Key constraint:** PT9 performs strict schema validation on load. A single wrong field causes the entire file to be rejected with "not compatible with this version."

---

## 2. Required Dependencies

Everything is self-contained in this folder — no external files needed.

| File | Purpose |
|---|---|
| `pkt_tool.py` | Encoder/decoder (Twofish/EAX) |
| `generator_base.py` | All helper classes and functions — import from here |
| `assets/generic_shell.xml` | Minimal PT9 document skeleton (VERSION, OPTIONS, metadata) |
| `assets/components.xml` | PT9 native device donor — ENGINE subtrees are cloned from this |

`generator_base.py` builds `PHYSICALWORKSPACE` entirely from scratch via the `PhysicalWorld` class. Do not rely on external shell `.pkt` files.

---

## 3. XML Document Structure

```xml
<?xml version='1.0' encoding='UTF-8'?>
<PACKETTRACER5>
  <VERSION>9.0.0.0810</VERSION>          <!-- MUST be exactly this -->
  <NETWORK>
    <DEVICES> ... </DEVICES>
    <LINKS> ... </LINKS>
    <SHAPETESTS/>
    <DESCRIPTION translate="false"/>
  </NETWORK>
  <PHYSICALWORKSPACE> ... </PHYSICALWORKSPACE>
  <GEOVIEW_GRAPHICSITEMS> ... </GEOVIEW_GRAPHICSITEMS>
  <OPTIONS> ... </OPTIONS>
  <!-- other elements copied from shell verbatim -->
</PACKETTRACER5>
```

**Rule:** Copy every element from the shell document verbatim **except** `NETWORK`, `PHYSICALWORKSPACE`, and `GEOVIEW_GRAPHICSITEMS`, which you replace with your own content.

---

## 4. Device Structure (`DEVICE` element)

Each device is a `<DEVICE>` element containing two children: `ENGINE` and `WORKSPACE`.

### 4.1 ENGINE

Holds all device configuration. **Clone the `ENGINE` subtree from `components.xml`** — never write it from scratch. After cloning, patch these fields:

```xml
<ENGINE>
  <TYPE>Router</TYPE>           <!-- device type string — see §6 -->
  <NAME>MyRouter</NAME>         <!-- display name — PATCH THIS -->
  <SAVE_REF_ID>save-ref-id:2054695854357871005</SAVE_REF_ID>  <!-- unique 18-digit ID — PATCH THIS -->
  <!-- ... hundreds of other fields copied verbatim from donor ... -->
  <RUNNINGCONFIG>
    <LINE>hostname MyRouter</LINE>
    <LINE>!</LINE>
    <!-- IOS CLI lines — PATCH THIS -->
  </RUNNINGCONFIG>
</ENGINE>
```

**Patch checklist after cloning:**
- `NAME` → device hostname
- `SAVE_REF_ID` → `"save-ref-id:" + str(random.randint(10**15, 10**19))`
- `RUNNINGCONFIG/LINE` elements → your IOS config
- All `MACADDRESS` and `BIA` elements inside `PORT` → fresh unique MACs

### 4.2 WORKSPACE

```xml
<WORKSPACE>
  <LOGICAL>
    <X>400</X>                  <!-- logical view X coordinate — PATCH -->
    <Y>300</Y>                  <!-- logical view Y coordinate — PATCH -->
    <MEM_ADDR>350000000</MEM_ADDR>     <!-- random 9-digit — PATCH -->
    <DEV_ADDR>1234567890</DEV_ADDR>    <!-- random 1-10 digit — PATCH, used in CABLE -->
    <DEVCLUSTERID>1-1</DEVCLUSTERID>   <!-- always "1-1" -->
  </LOGICAL>
  <PHYSICAL>{uuid1},{uuid2},{uuid3},{uuid4},{uuid5},{uuid6}</PHYSICAL>  <!-- UUID chain — see §7 -->
  <PHYSICAL_CPUR>
    <X_PN>0.15</X_PN>
    <Y_PN>0.05</Y_PN>
    <X>1</X>
    <Y>0</Y>
    <PARENT_PATH>{uuid1},{uuid2},{uuid3},{uuid4}</PARENT_PATH>
  </PHYSICAL_CPUR>
</WORKSPACE>
```

---

## 5. Link/Cable Structure (`LINK` element)

This is the most critical structure. PT9 rejects the file if any field is wrong or missing.

```xml
<LINK>
  <TYPE>eCopper</TYPE>
  <CABLE>
    <LENGTH>1</LENGTH>
    <FUNCTIONAL>true</FUNCTIONAL>
    <FROM>save-ref-id:2054695854357871005</FROM>    <!-- SAVE_REF_ID of device A -->
    <PORT>GigabitEthernet0/0/0</PORT>               <!-- port name on device A -->
    <TO>save-ref-id:4518457392071889495</TO>         <!-- SAVE_REF_ID of device B -->
    <PORT>FastEthernet0/1</PORT>                    <!-- port name on device B -->
    <FROM_DEVICE_MEM_ADDR>1692467581</FROM_DEVICE_MEM_ADDR>  <!-- DEV_ADDR of device A -->
    <TO_DEVICE_MEM_ADDR>399655412</TO_DEVICE_MEM_ADDR>       <!-- DEV_ADDR of device B -->
    <FROM_PORT_MEM_ADDR>1830483678</FROM_PORT_MEM_ADDR>      <!-- random unique ID -->
    <TO_PORT_MEM_ADDR>442865762</TO_PORT_MEM_ADDR>           <!-- random unique ID -->
    <GEO_VIEW_COLOR>#6ba72e</GEO_VIEW_COLOR>
    <IS_MANAGED_IN_RACK_VIEW>false</IS_MANAGED_IN_RACK_VIEW> <!-- REQUIRED — often forgotten -->
    <TYPE>eStraightThrough</TYPE>                            <!-- REQUIRED second TYPE tag -->
  </CABLE>
</LINK>
```

**Most common mistake:** Missing `<IS_MANAGED_IN_RACK_VIEW>false</IS_MANAGED_IN_RACK_VIEW>` and/or the second `<TYPE>eStraightThrough</TYPE>` inside `<CABLE>`. Both are required in PT9. Their absence causes "not compatible" rejection.

---

## 6. Device Types and Verified Port Names

These port names were empirically verified against PT9. Using wrong port names causes file rejection.

| `ENGINE/TYPE` | PT9 Model | Verified Port Names |
|---|---|---|
| `Router` | PT8200 | `GigabitEthernet0/0/0` … `GigabitEthernet0/0/3` |
| `Switch` | 2960-24TT | `FastEthernet0/1` … `FastEthernet0/24`, `GigabitEthernet0/1`, `GigabitEthernet0/2` |
| `Pc` | PC-PT | `FastEthernet0` |
| `Laptop` | Laptop-PT | `FastEthernet0` |
| `Server` | Server-PT | `FastEthernet0` |
| `ISA` | ISA-3000 | `GigabitEthernet1/1`, `GigabitEthernet1/2` (**1/x not 0/x!**) |
| `NetworkController` | WLC | `GigabitEthernet0`, `GigabitEthernet1` |
| `WirelessEndDevice` | AP | `Wireless0` |
| `MCUComponent` | IoT MCU | `Wireless0` |
| `Cloud` | Cloud-PT-Empty | `Port0` (connect manually in PT9) |

> **Critical ISA note:** ISA-3000 uses `GigabitEthernet1/1` and `GigabitEthernet1/2` — NOT `GigabitEthernet0/0` or `GigabitEthernet0/1`. This was the root cause of many failures.

### IOS Syntax by Device Type

| Type | IOS flavour | Example interface name in config |
|---|---|---|
| `Router` | IOS XE | `interface GigabitEthernet0/0/0` |
| `Switch` | IOS 15.0 (2960) | `interface FastEthernet0/1` |
| `ISA` | IOS (simulated ASA) | `interface GigabitEthernet1/1` |

---

## 7. Physical Workspace (`PHYSICALWORKSPACE`)

PT9 validates that every device's `WORKSPACE/PHYSICAL` UUID chain exists in the `PHYSICALWORKSPACE` tree. Failure causes "corrupted Physical Workspace data."

### 7.1 Tree Structure

These TYPE codes were verified empirically from native PT9 files. Using wrong codes causes the file to hang on load.

```
PHYSICALWORKSPACE
├── HOMERACK     ← UUID path to default "home" room (required!)
├── NODE (TYPE=0, Intercity)    W=20000 PATH=gGeoViewInterCity.png   UUID="{root-uuid}"
│   └── CHILDREN
│       └── NODE (TYPE=1, City)         W=2000  PATH=gGeoViewCity.png      UUID="{city-uuid}"
│           └── CHILDREN
│               └── NODE (TYPE=2, Building)     W=200   PATH=gGeoViewBuilding.png  UUID="{bld-uuid}"
│                   └── CHILDREN
│                       └── NODE (TYPE=3, Room)         W=20    PATH=grid_100x100.png     UUID="{room-uuid}"
│                           └── CHILDREN
│                               └── NODE (TYPE=4, Rack)         W=0 PATH=(none)           UUID="{rack-uuid}"
│                                   └── CHILDREN
│                                       └── NODE (TYPE=6, Device) W=0 PATH=(none)         UUID="{dev-uuid}"
├── BGPATH_TILED   false
├── INTERCITY_GRID X=2000 Y=1241 ENABLED=false
├── CITY_GRID      X=200  Y=123  ENABLED=false
├── BUILDING_GRID  X=20   Y=12   ENABLED=false
├── GENERIC_CONTAINER_GRID X=1 Y=1 ENABLED=false
├── GRID_COLOR     #dcdcdc
└── NOTES
```

All nodes at levels 0–3 require `SLOT=0`, `SUB_SLOT=0`, `ICP_CSX=0`, `ICP_CSY=0` trailing tags.  
All nodes require proper `W`, `H`, `D`, `SX`, `SY`, `PATH`, `INIT_*`, `SCALE_FACTOR` — see `generator_base.py` `PhysicalWorld._SPEC` for exact values.

### 7.2 PHYSICAL UUID Chain Format

```
{root-uuid},{city-uuid},{bld-uuid},{room-uuid},{rack-uuid},{dev-uuid}   ← inject_rack (6 elements)
{root-uuid},{city-uuid},{bld-uuid},{room-uuid},{dev-uuid}               ← inject_floor (5 elements, no rack)
```

`PHYSICAL_CPUR/PARENT_PATH` = same chain minus the last two (goes up to room level).

### 7.3 Strategy

Use `generator_base.py` — it builds everything from scratch using `assets/generic_shell.xml` as the document skeleton and `PhysicalWorld` to construct a correctly structured `PHYSICALWORKSPACE` tree. No external shell or pre-existing UUIDs required.

**Each device must have unique UUIDs** — never reuse room/rack/device UUIDs across devices. Duplicate UUIDs cause file rejection.

---

## 8. ID Generation Rules

```python
import random, uuid

random.seed(YOUR_SEED)  # Use a fixed seed for reproducibility

# Device SAVE_REF_ID (ENGINE field, referenced in CABLE FROM/TO)
def fresh_ref():
    return "save-ref-id:" + str(random.randint(10**15, 10**19))

# Device DEV_ADDR (WORKSPACE/LOGICAL, referenced in CABLE FROM/TO_DEVICE_MEM_ADDR)
def fresh_dev():
    return str(random.randint(100_000_000, 2_000_000_000))

# Device MEM_ADDR (WORKSPACE/LOGICAL, for internal PT tracking)
def fresh_mem():
    return str(random.randint(300_000_000, 400_000_000))

# Physical Workspace node UUIDs (standard UUID4 in curly braces)
def fresh_uuid():
    return "{" + str(uuid.uuid4()) + "}"

# MAC addresses (format: XXXX.XXXX.XXXX)
_counter = [0x00D0_FF00_0000]
def fresh_mac():
    _counter[0] += 1
    v = _counter[0].to_bytes(6, "big")
    return f"{v[0]:02X}{v[1]:02X}.{v[2]:02X}{v[3]:02X}.{v[4]:02X}{v[5]:02X}"
```

---

## 9. Common Errors and Fixes

| PT9 Error Message | Root Cause | Fix |
|---|---|---|
| "corrupted Physical Workspace data" | Device `PHYSICAL` chain references UUIDs not in the PW tree | Inject device nodes into PW tree; verify chain matches injected UUIDs |
| "not compatible with this version" | Wrong port name in `CABLE/PORT`, or missing `IS_MANAGED_IN_RACK_VIEW` / second `TYPE` in CABLE, or invalid ENGINE field | Check port names (§6); verify CABLE structure (§5); use PT9 donor ENGINEs |
| "requires Cisco Packet Tracer version X.X" | Wrong `VERSION` tag | Set `<VERSION>9.0.0.0810</VERSION>` |
| Duplicate UUID panic | Same UUID used for multiple PW nodes | Each room, rack, device node must have a unique `fresh_uuid()` |

### Divide-and-Conquer Debug Strategy

When a file fails:
1. Generate file with **all devices, zero links** — if this fails → PW UUID issue
2. Add links **one at a time** in separate files — first failing file identifies the bad link
3. For bad links: generate **2-device minimal files** testing each port name variant

---

## 10. What NOT to Do

- Never set `VERSION` to anything other than `9.0.0.0810`
- Never reuse `SAVE_REF_ID`, `DEV_ADDR`, or PW UUIDs across devices in the same file
- Never write `ENGINE` from scratch — always clone from `components.xml`
- Never use `GigabitEthernet0/x` for ISA (it uses `GigabitEthernet1/x`)
- Never use `FastEthernet0` for WirelessEndDevice or MCUComponent (they use `Wireless0`)
- Never use `GigabitEthernet0/0` for WLC (it uses `GigabitEthernet0` without slash)
- Never omit `IS_MANAGED_IN_RACK_VIEW` and second `TYPE` inside `CABLE`
