# PKT Generator — Craft Workflow

How to go from a **topology prompt** to a working `.pkt` file.

---

## Overview

```
Prompt (text)
    │
    ▼
[1] Design — map devices, links, VLANs, IP plan
    │
    ▼
[2] Write generator script (Python)
    │  ├─ Clone device ENGINEs from components.xml
    │  ├─ Inject device nodes into PHYSICALWORKSPACE
    │  ├─ Wire links with correct port names
    │  └─ Assemble PACKETTRACER5 document
    │
    ▼
[3] Generate XML
    │
    ▼
[4] Encode XML → .pkt  (pkt_tool.py)
    │
    ▼
[5] Test in PT9  →  if error, divide-and-conquer (see §5)
    │
    ▼
[6] Iterate until opens cleanly
```

---

## Step 1 — Design

Before writing a single line of Python, answer these questions:

### 1a. Devices
List every device with:
- **Name** (hostname)
- **Type** (Router / Switch / ISA / Server / Pc / WirelessEndDevice / MCUComponent / NetworkController / Cloud)
- **Building** (which building of the ESPRIT shell it lives in)
- **Rack or floor?** (servers/switches → rack; PCs/APs/MCUs → floor)
- **Logical X,Y** (spread them out; avoid overlap)

### 1b. Links
List every cable with:
- Device A name + **exact port name** (see README §6)
- Device B name + **exact port name**

Use the verified port name table. When unsure, generate a 2-device test file first.

### 1c. IP Plan
Assign:
- VLANs and subnets (use VLSM — /27 or /28 for small segments like IoT/DMZ)
- Gateway IPs (SVIs on L3 switches)
- Static IPs for servers
- DHCP ranges for user segments

### 1d. IOS Configs
Write the IOS CLI lines for each managed device. Embed these as Python lists of strings.

---

## Step 2 — Script Structure

A generator script follows this skeleton:

```python
#!/usr/bin/env python3
import copy, random, subprocess, uuid, xml.etree.ElementTree as ET
from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────
ROOT      = Path(__file__).resolve().parent.parent   # repo root
DONOR_XML = ROOT / "labs" / "components.xml"         # device donor
SHELL_PKT = ROOT / "esprit_campus_buildings.pkt"     # PT9 shell skeleton
SHELL_XML = ROOT / "labs" / "_pt9_shell.xml"         # decoded shell (temp)
OUT_XML   = ROOT / "labs" / "my_topology.xml"
OUT_PKT   = ROOT / "labs" / "my_topology.pkt"
pkt_tool  = ROOT / "PKT_Generator_V1.0" / "pkt_tool.py"

# ── ID generators ──────────────────────────────────────────────────────────
random.seed(42)  # fixed seed for reproducibility
def fresh_uuid(): return "{" + str(uuid.uuid4()) + "}"
def fresh_ref():  return "save-ref-id:" + str(random.randint(10**15, 10**19))
def fresh_mem():  return str(random.randint(300_000_000, 400_000_000))
def fresh_dev():  return str(random.randint(100_000_000, 2_000_000_000))
_mac = [0x00D0_FF00_0000]
def fresh_mac():
    _mac[0] += 1; v = _mac[0].to_bytes(6, "big")
    return f"{v[0]:02X}{v[1]:02X}.{v[2]:02X}{v[3]:02X}.{v[4]:02X}{v[5]:02X}"

# ── Helpers ────────────────────────────────────────────────────────────────
# (copy from generator_base.py — sub, find_type, inject_rack, inject_floor,
#  set_physical, clone_device, build_link)

# ── IOS configs ────────────────────────────────────────────────────────────
def ios_core_switch(): return ["hostname Core", "ip routing", ...]
def ios_access_x():    return ["hostname Access_X", ...]

# ── Main ───────────────────────────────────────────────────────────────────
def main():
    # 1. Decode shell
    subprocess.run(["python3", str(pkt_tool), "decode",
                    "-o", str(SHELL_XML), str(SHELL_PKT)], check=True)

    donor = ET.parse(str(DONOR_XML)).getroot()
    shell = ET.parse(str(SHELL_XML)).getroot()

    # 2. Clone devices
    core = clone_device(donor, "Switch", "CoreSwitch", "400","300", ios_core_switch())
    pc1  = clone_device(donor, "Pc",     "PC1",        "200","400", None)
    # ... more devices ...

    all_devices = [core, pc1, ...]

    # 3. Build Physical Workspace
    pw = copy.deepcopy(shell.find("PHYSICALWORKSPACE"))
    phys, pp = inject_rack(pw, BLD_DC, "CoreSwitch"); set_physical(core["el"], phys, pp)
    phys, pp = inject_floor(pw, BLD_C,  "PC1");       set_physical(pc1["el"],  phys, pp)

    # 4. Assemble document
    doc = ET.Element("PACKETTRACER5")
    for el in shell:
        if el.tag == "NETWORK":
            net      = ET.SubElement(doc, "NETWORK")
            devs_el  = ET.SubElement(net, "DEVICES")
            links_el = ET.SubElement(net, "LINKS")
            ET.SubElement(net, "SHAPETESTS")
            d = ET.SubElement(net, "DESCRIPTION"); d.set("translate", "false")
            for d in all_devices: devs_el.append(d["el"])
            # Links
            build_link(links_el, core, "FastEthernet0/1", pc1, "FastEthernet0")
        elif el.tag == "PHYSICALWORKSPACE":
            doc.append(pw)
        else:
            doc.append(copy.deepcopy(el))

    # 5. Write XML + encode to .pkt
    ET.indent(doc, "  ")
    ET.ElementTree(doc).write(str(OUT_XML), encoding="UTF-8", xml_declaration=True)
    subprocess.run(["python3", str(pkt_tool), "encode",
                    "-o", str(OUT_PKT), str(OUT_XML)], check=True)
    print(f"Done → {OUT_PKT}")

if __name__ == "__main__":
    main()
```

---

## Step 3 — Clone Device Pattern

```python
def clone_device(donor_root, dtype, name, lx, ly, ios_lines=None):
    dev = copy.deepcopy(find_type(donor_root, dtype))
    eng = dev.find("ENGINE")

    eng.find("NAME").text = name
    eng.find("SAVE_REF_ID").text = fresh_ref()

    ws  = dev.find("WORKSPACE")
    log = ws.find("LOGICAL")
    log.find("X").text = lx
    log.find("Y").text = ly
    log.find("MEM_ADDR").text   = fresh_mem()
    dev_addr = fresh_dev()
    log.find("DEV_ADDR").text   = dev_addr
    log.find("DEVCLUSTERID").text = "1-1"

    cs = eng.find("COORD_SETTINGS")
    if cs is not None:
        cs.find("X_COORD").text = lx
        cs.find("Y_COORD").text = ly

    # Unique MACs on all ports
    for port in eng.findall(".//PORT"):
        m = fresh_mac()
        for tag in ("MACADDRESS", "BIA"):
            el = port.find(tag)
            if el is not None: el.text = m

    # Inject IOS config
    if ios_lines is not None:
        rc = eng.find("RUNNINGCONFIG")
        if rc is not None:
            for ln in rc.findall("LINE"): rc.remove(ln)
            for text in ios_lines:
                sub(rc, "LINE", text)

    return {"el": dev, "ref": eng.find("SAVE_REF_ID").text, "mem": dev_addr, "name": name}
```

---

## Step 4 — Physical Workspace Injection Pattern

```python
def inject_rack(pw, bld_uid, dev_name):
    """Add Room → Rack → Device into bld_uid. Returns (phys_chain, parent_path)."""
    root_n = pw.find("NODE")
    bld_n  = find_pw_node(root_n, bld_uid)   # traverse tree to find building node
    ch = bld_n.find("CHILDREN")
    if ch is None: ch = ET.SubElement(bld_n, "CHILDREN")

    room_uid = fresh_uuid()
    rack_uid = fresh_uuid()
    dev_uid  = fresh_uuid()

    # TYPE: 3=Room/Closet, 4=Rack, 6=Device
    room_n = make_pw_node(ch,                   "3", "Closet", room_uid)
    rack_n = make_pw_node(room_n.find("CHILDREN"), "4", "Rack",   rack_uid)
    make_pw_node(rack_n.find("CHILDREN"),          "6", dev_name, dev_uid)

    phys = f"{SHELL_ROOT},{SHELL_ESPRIT},{bld_uid},{room_uid},{rack_uid},{dev_uid}"
    pp   = f"{SHELL_ROOT},{SHELL_ESPRIT},{bld_uid},{room_uid}"
    return phys, pp

def inject_floor(pw, bld_uid, dev_name):
    """Add Device directly onto building floor (no rack). For PCs, APs, MCUs."""
    root_n = pw.find("NODE")
    bld_n  = find_pw_node(root_n, bld_uid)
    ch = bld_n.find("CHILDREN")
    if ch is None: ch = ET.SubElement(bld_n, "CHILDREN")

    dev_uid = fresh_uuid()
    make_pw_node(ch, "6", dev_name, dev_uid)

    phys = f"{SHELL_ROOT},{SHELL_ESPRIT},{bld_uid},{dev_uid}"
    pp   = f"{SHELL_ROOT},{SHELL_ESPRIT},{bld_uid}"
    return phys, pp
```

---

## Step 5 — Testing Strategy (Divide and Conquer)

### Phase A: Physical Workspace only

Generate file with all devices, **zero links**.

```
PT9 opens it?
├─ YES → PW is fine. Problem will be in links.
└─ NO  → PW UUID issue. Check:
         - Each device has unique room/rack/device UUIDs
         - PHYSICAL chain UUIDs actually exist in the PW tree
         - PARENT_PATH is the chain minus the last segment
```

### Phase B: Cumulative link testing

Add links one at a time. File N contains links 1..N.

```
First file that fails = bad link N.
Now you know exactly which cable to fix.
```

### Phase C: Port name probes

For the bad link, generate 2-device minimal files testing different port names:

```
portA_sw_pc.pkt      Switch Fa0/1 → PC Fa0           (baseline)
portB_isa_gi11.pkt   ISA Gi1/1   → Router Gi0/0/0   (guess 1)
portC_isa_gi10.pkt   ISA Gi1/0   → Router Gi0/0/0   (guess 2)
...
```

First one that opens = correct port name.

---

## Step 6 — Encoding Command

```bash
python3 pkt_tool.py encode -o output.pkt input.xml
```

The encoder:
1. Reads the XML
2. Compresses with zlib
3. Applies stage-2 obfuscation
4. Encrypts with Twofish/EAX
5. Applies stage-1 obfuscation
6. Writes the `.pkt` binary

No configuration needed — the key is hardcoded to match PT9.

---

## Quick Reference Checklist

Before encoding, verify:

- [ ] `VERSION` = `9.0.0.0810`
- [ ] Every device has a unique `SAVE_REF_ID`
- [ ] Every device has a unique `DEV_ADDR`
- [ ] Every PW node (room/rack/device) has a unique UUID
- [ ] Every `PHYSICAL` chain exists in the PW tree
- [ ] Every `CABLE` has `IS_MANAGED_IN_RACK_VIEW` and second `TYPE` tag
- [ ] Port names match the verified table (README §6)
- [ ] `CABLE/FROM` references `SAVE_REF_ID` (not `NAME`)
- [ ] `CABLE/FROM_DEVICE_MEM_ADDR` references `DEV_ADDR` (not `MEM_ADDR`)
