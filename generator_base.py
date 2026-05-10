#!/usr/bin/env python3
"""
PKT Generator Base v1.1 — Self-contained PT9 topology generator.

Fully independent — only needs files inside this folder:
    assets/components.xml   → device donor (all PT9 device types)
    assets/generic_shell.xml → minimal PT9 document structure

Usage:
    1. Copy this file to your project as build_my_topology.py
    2. Define buildings with add_city() / add_building()
    3. Clone devices with clone_device(), place with inject_rack()/inject_floor()
    4. Wire cables with build_link()
    5. Call generate(out_pkt_path)

Quick example at the bottom of this file (if __name__ == "__main__").
"""

import copy, random, subprocess, uuid, xml.etree.ElementTree as ET
from pathlib import Path

# ── Locate assets relative to this file ───────────────────────────────────────
_HERE      = Path(__file__).resolve().parent
ASSETS_DIR = _HERE / "assets"
DONOR_XML  = ASSETS_DIR / "components.xml"
SHELL_XML  = ASSETS_DIR / "generic_shell.xml"
PKT_TOOL   = _HERE / "pkt_tool.py"

for _p in (DONOR_XML, SHELL_XML, PKT_TOOL):
    if not _p.exists():
        raise SystemExit(f"[generator_base] Missing asset: {_p}")

# ══════════════════════════════════════════════════════════════════════════════
# ID GENERATORS
# ══════════════════════════════════════════════════════════════════════════════
random.seed(2026)   # change seed per project for different (reproducible) IDs

def fresh_uuid() -> str:
    return "{" + str(uuid.uuid4()) + "}"

def fresh_ref() -> str:
    """ENGINE SAVE_REF_ID — used in CABLE FROM/TO."""
    return "save-ref-id:" + str(random.randint(10**15, 10**19))

def fresh_mem() -> str:
    """WORKSPACE/LOGICAL MEM_ADDR."""
    return str(random.randint(300_000_000, 400_000_000))

def fresh_dev() -> str:
    """WORKSPACE/LOGICAL DEV_ADDR — used in CABLE FROM/TO_DEVICE_MEM_ADDR."""
    return str(random.randint(100_000_000, 2_000_000_000))

_mac_ctr = [0x00D0_FF00_0000]
def fresh_mac() -> str:
    _mac_ctr[0] += 1
    v = _mac_ctr[0].to_bytes(6, "big")
    return f"{v[0]:02X}{v[1]:02X}.{v[2]:02X}{v[3]:02X}.{v[4]:02X}{v[5]:02X}"

# ══════════════════════════════════════════════════════════════════════════════
# XML HELPERS
# ══════════════════════════════════════════════════════════════════════════════
def sub(parent: ET.Element, tag: str, text: str = "") -> ET.Element:
    el = ET.SubElement(parent, tag)
    el.text = text
    return el

def find_type(root: ET.Element, dtype: str) -> ET.Element:
    """Return the first DEVICE in donor whose ENGINE/TYPE matches dtype."""
    for d in root.findall("./NETWORK/DEVICES/DEVICE"):
        if d.find("ENGINE").findtext("TYPE", "") == dtype:
            return d
    raise KeyError(
        f"No donor device with TYPE={dtype!r}.\n"
        "Valid types: Router Switch ISA Pc Laptop Server NetworkController "
        "WirelessEndDevice MCUComponent Cloud DslModem CableModem"
    )

# ══════════════════════════════════════════════════════════════════════════════
# PHYSICAL WORKSPACE — build from scratch, no campus dependency
# ══════════════════════════════════════════════════════════════════════════════
class PhysicalWorld:
    """
    Manages the PHYSICALWORKSPACE tree.
    Users define cities and buildings; devices are injected into buildings.

    Hierarchy (PT9 TYPE codes verified from native files):
        Intercity (TYPE=0, root, auto-created)
        └── City  (TYPE=1, add_city)
            └── Building  (TYPE=2, add_building)
                ├── Room (TYPE=3) → Rack (TYPE=4) → Device (TYPE=6) — inject_rack
                └── Room (TYPE=3) → Device (TYPE=6)                 — inject_floor

    Node geometry values and PATH strings are required by PT9 and must exactly
    match the native structure extracted from working .pkt files.
    """

    # Per-type geometry/path/flags extracted from native PT9 files
    _SPEC = {
        "0": dict(X="0",   Y="0",   SX="5.8072",    SY="5.8072",    W="20000", H="12415.8", D="30.48",
                  PATH="../art/Background/gGeoViewInterCity.png",
                  SPW="0",   SPH="0",   IW="20000", IH="12415.8", ID="30.48",
                  ISX="5.8072",    ISY="5.8072",    ISZ="5.8072",    SF="0.296296", slot=True),
        "1": dict(X="200", Y="200", SX="0.58072",   SY="0.58072",   W="2000",  H="1238.1",  D="30.48",
                  PATH="../art/Background/gGeoViewCity.png",
                  SPW="344", SPH="213", IW="2000",  IH="1238.1",  ID="30.48",
                  ISX="0.58072",   ISY="0.58072",   ISZ="0.58072",   SF="1",        slot=True),
        "2": dict(X="100", Y="100", SX="0.0580719", SY="0.0580719", W="200",   H="125.261", D="3.6576",
                  PATH="../art/Background/gGeoViewBuilding.png",
                  SPW="0",   SPH="0",   IW="200",   IH="125.261", ID="3.6576",
                  ISX="0.0580719", ISY="0.0580719", ISZ="0.0580719", SF="1",        slot=True),
        "3": dict(X="861", Y="300", SX="0.2",       SY="0.2",       W="20",    H="20",      D="3.6576",
                  PATH="../art/Background/grid_100x100.png",
                  SPW="0",   SPH="0",   IW="20",    IH="20",      ID="3.6576",
                  ISX="0.2",       ISY="0.2",       ISZ="0.2",       SF="1",        slot=True),
        "4": dict(X="0",   Y="0",   SX="1",         SY="1",         W="0",     H="0",       D="0",
                  PATH=None,
                  SPW="0",   SPH="0",   IW="0",     IH="0",       ID="0",
                  ISX="1",         ISY="1",         ISZ="1",         SF="1",        slot=False),
        "6": dict(X="1",   Y="0",   SX="1",         SY="1",         W="0",     H="0",       D="0",
                  PATH=None,
                  SPW="0",   SPH="0",   IW="0",     IH="0",       ID="0",
                  ISX="1",         ISY="1",         ISZ="1",         SF="1",        slot=False),
    }

    def __init__(self):
        self._root_uid = fresh_uuid()
        self._cities: dict[str, str]   = {}   # city_name → uid
        self._buildings: dict[str, str] = {}   # building_name → uid
        self._city_of: dict[str, str]  = {}   # building_name → city_name
        self._city_bld_ctr: dict[str, int] = {}  # city_name → #buildings (for X offset)
        self._homerack_el: ET.Element | None = None
        self._homerack_set = False

        # Build the PHYSICALWORKSPACE element with all required companion children
        self.pw = ET.Element("PHYSICALWORKSPACE")
        self._homerack_el = sub(self.pw, "HOMERACK", "")   # filled on first inject
        self._root_node = self._make_node(self.pw, "0", "Intercity", self._root_uid)
        sub(self.pw, "BGPATH_TILED", "false")
        for tag, gx, gy in [("INTERCITY_GRID", "2000", "1241"),
                             ("CITY_GRID",      "200",  "123"),
                             ("BUILDING_GRID",  "20",   "12"),
                             ("GENERIC_CONTAINER_GRID", "1", "1")]:
            g = ET.SubElement(self.pw, tag)
            sub(g, "X", gx); sub(g, "Y", gy); sub(g, "ENABLED", "false")
        sub(self.pw, "GRID_COLOR", "#dcdcdc")
        ET.SubElement(self.pw, "NOTES")

    # ── Public API ────────────────────────────────────────────────────────────
    def add_city(self, name: str) -> str:
        """Add a City node (TYPE=1). Returns its UUID."""
        uid = fresh_uuid()
        self._cities[name] = uid
        self._city_bld_ctr[name] = 0
        city_idx = len(self._cities) - 1
        # Stagger cities horizontally inside Intercity view
        x_pos = str(200 + city_idx * 3000)
        ch = self._root_node.find("CHILDREN")
        self._make_node(ch, "1", name, uid, x=x_pos)
        return uid

    def add_building(self, name: str, city: str) -> str:
        """Add a Building node (TYPE=2) under the given city. Returns its UUID."""
        if city not in self._cities:
            raise KeyError(f"City {city!r} not found. Call add_city() first.")
        city_node = self._find(self._root_node, self._cities[city])
        uid = fresh_uuid()
        self._buildings[name] = uid
        self._city_of[name] = city
        bld_idx = self._city_bld_ctr[city]
        self._city_bld_ctr[city] += 1
        # Stagger buildings horizontally inside City view
        x_pos = str(100 + bld_idx * 300)
        ch = city_node.find("CHILDREN")
        self._make_node(ch, "2", name, uid, x=x_pos)
        return uid

    def inject_rack(self, building: str, dev_name: str) -> tuple[str, str]:
        """
        Add Room(TYPE=3) → Rack(TYPE=4) → Device(TYPE=6) into the building.
        Use for: routers, switches, servers (rack-mounted equipment).
        Returns (phys_chain, parent_path) — pass directly to set_physical().
        """
        bld_uid  = self._bld_uid(building)
        city_uid = self._cities[self._city_of[building]]
        bld_node = self._find(self._root_node, bld_uid)
        ch = bld_node.find("CHILDREN")

        room_uid = fresh_uuid()
        rack_uid = fresh_uuid()
        dev_uid  = fresh_uuid()
        room_n = self._make_node(ch,                       "3", "Closet", room_uid)
        rack_n = self._make_node(room_n.find("CHILDREN"),  "4", "Rack",   rack_uid)
        self._make_node(rack_n.find("CHILDREN"),           "6", dev_name, dev_uid)

        phys = f"{self._root_uid},{city_uid},{bld_uid},{room_uid},{rack_uid},{dev_uid}"
        pp   = f"{self._root_uid},{city_uid},{bld_uid},{room_uid}"
        self._maybe_set_homerack(f"{self._root_uid},{city_uid},{bld_uid},{room_uid}")
        return phys, pp

    def inject_floor(self, building: str, dev_name: str) -> tuple[str, str]:
        """
        Add Room(TYPE=3) → Device(TYPE=6) into the building (no rack).
        Use for: PCs, laptops, APs (WirelessEndDevice), IoT (MCUComponent).
        Returns (phys_chain, parent_path).
        """
        bld_uid  = self._bld_uid(building)
        city_uid = self._cities[self._city_of[building]]
        bld_node = self._find(self._root_node, bld_uid)
        ch = bld_node.find("CHILDREN")

        room_uid = fresh_uuid()
        dev_uid  = fresh_uuid()
        room_n = self._make_node(ch,                      "3", "Floor", room_uid)
        self._make_node(room_n.find("CHILDREN"),          "6", dev_name, dev_uid)

        phys = f"{self._root_uid},{city_uid},{bld_uid},{room_uid},{dev_uid}"
        pp   = f"{self._root_uid},{city_uid},{bld_uid},{room_uid}"
        self._maybe_set_homerack(f"{self._root_uid},{city_uid},{bld_uid},{room_uid}")
        return phys, pp

    def verify(self) -> None:
        """Assert all node UUIDs in the tree are unique."""
        seen = []
        def _walk(n):
            uid = n.findtext("UUID_STR", "").strip()
            if uid:
                seen.append(uid)
            ch = n.find("CHILDREN")
            if ch is not None:
                for c in ch.findall("NODE"):
                    _walk(c)
        _walk(self._root_node)
        dupes = {u for u in seen if seen.count(u) > 1}
        if dupes:
            raise ValueError(f"Duplicate PW UUIDs (PT9 will reject): {dupes}")
        print(f"[+] PW OK — {len(seen)} unique nodes")

    # ── Internal helpers ──────────────────────────────────────────────────────
    def _bld_uid(self, name: str) -> str:
        if name not in self._buildings:
            raise KeyError(f"Building {name!r} not found. Call add_building() first.")
        return self._buildings[name]

    def _maybe_set_homerack(self, path: str) -> None:
        if not self._homerack_set:
            self._homerack_el.text = path
            self._homerack_set = True

    @classmethod
    def _make_node(cls, parent: ET.Element, ntype: str,
                   name: str, uid: str, x: str | None = None) -> ET.Element:
        """Create a PHYSICALWORKSPACE NODE with correct PT9 geometry per type."""
        s = cls._SPEC[ntype]
        n = ET.SubElement(parent, "NODE")
        sub(n, "X",    x if x is not None else s["X"])
        sub(n, "Y",    s["Y"])
        sub(n, "TYPE", ntype)
        sub(n, "NAME", name)
        sub(n, "SX",   s["SX"])
        sub(n, "SY",   s["SY"])
        sub(n, "W",    s["W"])
        sub(n, "H",    s["H"])
        sub(n, "D",    s["D"])
        path_el = ET.SubElement(n, "PATH")
        path_el.text = s["PATH"]           # may be None → renders as <PATH />
        ET.SubElement(n, "CHILDREN")
        sub(n, "MANUAL_SCALING",       "false")
        sub(n, "SCALED_PIXMAP_WIDTH",  s["SPW"])
        sub(n, "SCALED_PIXMAP_HEIGHT", s["SPH"])
        sub(n, "INIT_WIDTH",           s["IW"])
        sub(n, "INIT_HEIGHT",          s["IH"])
        sub(n, "INIT_DEPTH",           s["ID"])
        sub(n, "INIT_SX",              s["ISX"])
        sub(n, "INIT_SY",              s["ISY"])
        sub(n, "INIT_SZ",              s["ISZ"])
        sub(n, "BG_TILED",             "false")
        sub(n, "CUSTOM_IMAGE_WIDTH",   "-1")
        sub(n, "CUSTOM_IMAGE_HEIGHT",  "-1")
        sub(n, "SCALE_FACTOR",         s["SF"])
        ET.SubElement(n, "ENVIRONMENT")
        sub(n, "UUID_STR", uid)
        if s["slot"]:
            sub(n, "SLOT",      "0")
            sub(n, "SUB_SLOT",  "0")
            sub(n, "ICP_CSX",   "0")
            sub(n, "ICP_CSY",   "0")
        return n

    @staticmethod
    def _find(node: ET.Element, uid: str) -> ET.Element | None:
        if node.findtext("UUID_STR", "").strip() == uid:
            return node
        ch = node.find("CHILDREN")
        if ch is not None:
            for c in ch.findall("NODE"):
                r = PhysicalWorld._find(c, uid)
                if r is not None:
                    return r
        return None

# ══════════════════════════════════════════════════════════════════════════════
# DEVICE — set physical location
# ══════════════════════════════════════════════════════════════════════════════
def set_physical(dev_el: ET.Element, phys: str, pp: str) -> None:
    """Write PHYSICAL and PHYSICAL_CPUR chains into a device WORKSPACE."""
    ws = dev_el.find("WORKSPACE")
    for tag in ("PHYSICAL", "PHYSICAL_CPUR"):
        old = ws.find(tag)
        if old is not None: ws.remove(old)
    sub(ws, "PHYSICAL", phys)
    cpur = ET.SubElement(ws, "PHYSICAL_CPUR")
    sub(cpur, "X_PN", "0.15"); sub(cpur, "Y_PN", "0.05")
    sub(cpur, "X", "1");        sub(cpur, "Y", "0")
    sub(cpur, "PARENT_PATH", pp)

# ══════════════════════════════════════════════════════════════════════════════
# DEVICE CLONER
# ══════════════════════════════════════════════════════════════════════════════
def clone_device(dtype: str,
                 name: str,
                 lx: str, ly: str,
                 ios_lines: list | None = None,
                 _donor_cache: dict = {}) -> dict:
    """
    Clone a device from components.xml, patch all unique IDs, and optionally
    inject IOS running config.

    Parameters
    ----------
    dtype     : ENGINE/TYPE — see PORT_NAMES.md for all valid values
    name      : device hostname shown in PT9
    lx, ly    : logical-view X,Y coordinates (strings)
    ios_lines : list of IOS CLI strings for RUNNINGCONFIG, or None to keep default

    Returns dict:
        "el"   → patched DEVICE Element   (append to DEVICES)
        "ref"  → SAVE_REF_ID              (use in build_link() as dev_a/dev_b)
        "mem"  → DEV_ADDR                 (used internally by build_link)
        "name" → name string

    Verified dtype values and their port names:
        "Router"            → GigabitEthernet0/0/0 … 0/0/3
        "Switch"            → FastEthernet0/1 … 0/24, GigabitEthernet0/1, 0/2
        "ISA"               → GigabitEthernet1/1, GigabitEthernet1/2  (NOT 0/x!)
        "NetworkController" → GigabitEthernet0, GigabitEthernet1
        "Pc"                → FastEthernet0
        "Laptop"            → FastEthernet0
        "Server"            → FastEthernet0
        "WirelessEndDevice" → Wireless0
        "MCUComponent"      → Wireless0
        "Cloud"             → Port0  (connect manually in PT9)
    """
    # Lazy-load donor once
    if "root" not in _donor_cache:
        _donor_cache["root"] = ET.parse(str(DONOR_XML)).getroot()
    donor_root = _donor_cache["root"]

    dev = copy.deepcopy(find_type(donor_root, dtype))
    eng = dev.find("ENGINE")

    eng.find("NAME").text        = name
    ref_id = fresh_ref()
    eng.find("SAVE_REF_ID").text = ref_id

    ws  = dev.find("WORKSPACE")
    log = ws.find("LOGICAL")
    log.find("X").text            = lx
    log.find("Y").text            = ly
    log.find("MEM_ADDR").text     = fresh_mem()
    dev_addr = fresh_dev()
    log.find("DEV_ADDR").text     = dev_addr
    log.find("DEVCLUSTERID").text = "1-1"

    cs = eng.find("COORD_SETTINGS")
    if cs is not None:
        cs.find("X_COORD").text = lx
        cs.find("Y_COORD").text = ly

    for port in eng.findall(".//PORT"):
        m = fresh_mac()
        for tag in ("MACADDRESS", "BIA"):
            el = port.find(tag)
            if el is not None: el.text = m

    if ios_lines is not None:
        rc = eng.find("RUNNINGCONFIG")
        if rc is not None:
            for ln in rc.findall("LINE"): rc.remove(ln)
            for text in ios_lines: sub(rc, "LINE", text)

    return {"el": dev, "ref": ref_id, "mem": dev_addr, "name": name}

# ══════════════════════════════════════════════════════════════════════════════
# LINK BUILDER
# ══════════════════════════════════════════════════════════════════════════════
def build_link(links_el: ET.Element,
               dev_a: dict, port_a: str,
               dev_b: dict, port_b: str) -> None:
    """
    Add a copper straight-through cable between two devices.
    See PORT_NAMES.md for verified port names per device type.

    Both IS_MANAGED_IN_RACK_VIEW and the second TYPE tag inside CABLE
    are required by PT9. Their absence causes silent file rejection.
    """
    link = ET.SubElement(links_el, "LINK")
    sub(link, "TYPE", "eCopper")
    cable = ET.SubElement(link, "CABLE")
    sub(cable, "LENGTH",    "1")
    sub(cable, "FUNCTIONAL","true")
    sub(cable, "FROM",      dev_a["ref"])
    sub(cable, "PORT",      port_a)
    sub(cable, "TO",        dev_b["ref"])
    sub(cable, "PORT",      port_b)
    sub(cable, "FROM_DEVICE_MEM_ADDR", dev_a["mem"])
    sub(cable, "TO_DEVICE_MEM_ADDR",   dev_b["mem"])
    sub(cable, "FROM_PORT_MEM_ADDR",   fresh_dev())
    sub(cable, "TO_PORT_MEM_ADDR",     fresh_dev())
    sub(cable, "GEO_VIEW_COLOR",       "#6ba72e")
    sub(cable, "IS_MANAGED_IN_RACK_VIEW", "false")   # REQUIRED
    sub(cable, "TYPE", "eStraightThrough")            # REQUIRED second TYPE

# ══════════════════════════════════════════════════════════════════════════════
# DOCUMENT ASSEMBLY + ENCODE
# ══════════════════════════════════════════════════════════════════════════════
def generate(out_pkt: str | Path,
             all_devices: list,
             world: PhysicalWorld,
             wire_fn,
             out_xml: str | Path | None = None) -> None:
    """
    Assemble the PACKETTRACER5 document and encode to .pkt.

    Parameters
    ----------
    out_pkt     : output .pkt path
    all_devices : list of clone_device() result dicts
    world       : PhysicalWorld instance (after all inject calls)
    wire_fn     : callable(links_el) — call build_link() inside it
    out_xml     : optional path to save intermediate XML (for debugging)
    """
    out_pkt = Path(out_pkt)
    out_xml = Path(out_xml) if out_xml else out_pkt.with_suffix(".xml")

    world.verify()

    # Index shell elements by tag for lookup
    shell = ET.parse(str(SHELL_XML)).getroot()
    shell_map: dict[str, ET.Element] = {}
    for el in shell:
        if el.tag not in ("GENERATOR_META", "NETWORK", "PHYSICALWORKSPACE"):
            shell_map[el.tag] = el

    # Build NETWORK
    net = ET.Element("NETWORK")
    devs_el  = ET.SubElement(net, "DEVICES")
    links_el = ET.SubElement(net, "LINKS")
    ET.SubElement(net, "SHAPETESTS")
    desc = ET.SubElement(net, "DESCRIPTION")
    desc.set("translate", "false")
    for d in all_devices:
        devs_el.append(d["el"])
    wire_fn(links_el)

    # Enforce the exact PT9 element order (verified from working files)
    PT9_ORDER = [
        "VERSION", "PIXMAPBANK", "MOVIEBANK",
        "NETWORK",              # ← our built NETWORK
        "SCENARIOSET", "OPTIONS",
        "PHYSICALWORKSPACE",    # ← our built PW (must be here, not at end)
        "FILTERS", "CLUSTERS", "LINES", "RECTANGLES", "ELLIPSES", "POLYGONS",
        "USER_PROFILE", "MULTIUSER",
        "GEOVIEW_GRAPHICSITEMS",
        "SCRIPT_MODULE", "CODE_TESTING", "COMMAND_LOGS", "CEPS", "EXT_PORT_MGR",
    ]

    doc = ET.Element("PACKETTRACER5")
    for tag in PT9_ORDER:
        if tag == "NETWORK":
            doc.append(net)
        elif tag == "PHYSICALWORKSPACE":
            doc.append(world.pw)
        elif tag in shell_map:
            doc.append(copy.deepcopy(shell_map[tag]))
        # skip tags not present in shell (tolerated by PT9)

    # Encode
    ET.indent(doc, "  ")
    out_xml.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(doc).write(str(out_xml), encoding="UTF-8", xml_declaration=True)
    print(f"[+] XML → {out_xml}")

    r = subprocess.run(
        ["python3", str(PKT_TOOL), "encode", "-o", str(out_pkt), str(out_xml)],
        capture_output=False,
    )
    if r.returncode != 0:
        raise SystemExit("[!] pkt_tool encode failed")
    print(f"[+] PKT → {out_pkt}")

# ══════════════════════════════════════════════════════════════════════════════
# EXAMPLE — Two-building topology (replace with your own)
# ══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    from pathlib import Path

    OUT_PKT = Path(__file__).parent.parent / "labs" / "example_two_buildings.pkt"

    # ── 1. Define physical world ─────────────────────────────────────────────
    world = PhysicalWorld()
    city  = world.add_city("MyCampus")
    world.add_building("DataCenter", city="MyCampus")
    world.add_building("BuildingA",  city="MyCampus")
    world.add_building("BuildingB",  city="MyCampus")

    # ── 2. Clone devices ─────────────────────────────────────────────────────
    router = clone_device("Router", "Router",    "400", "200", [
        "!", "hostname Router",
        "interface GigabitEthernet0/0/0",
        " ip address 10.0.1.1 255.255.255.0", " no shutdown",
        "interface GigabitEthernet0/0/1",
        " ip address 10.0.2.1 255.255.255.0", " no shutdown",
        "!", "end",
    ])
    sw_a = clone_device("Switch", "Switch_A", "200", "350", [
        "!", "hostname Switch_A",
        "interface FastEthernet0/1",
        " description Uplink-to-Router",
        "interface FastEthernet0/2",
        " switchport mode access", " switchport access vlan 10",
        "!", "end",
    ])
    sw_b = clone_device("Switch", "Switch_B", "600", "350", [
        "!", "hostname Switch_B",
        "interface FastEthernet0/1",
        " description Uplink-to-Router",
        "interface FastEthernet0/2",
        " switchport mode access", " switchport access vlan 20",
        "!", "end",
    ])
    pc_a = clone_device("Pc",     "PC_A",    "100", "500", None)
    pc_b = clone_device("Pc",     "PC_B",    "700", "500", None)
    srv  = clone_device("Server", "Server",  "400", "500", None)

    all_devices = [router, sw_a, sw_b, pc_a, pc_b, srv]

    # ── 3. Place devices in physical world ───────────────────────────────────
    phys, pp = world.inject_rack("DataCenter", "Router"); set_physical(router["el"], phys, pp)
    phys, pp = world.inject_rack("DataCenter", "Server"); set_physical(srv["el"],    phys, pp)
    phys, pp = world.inject_rack("BuildingA",  "Switch_A"); set_physical(sw_a["el"], phys, pp)
    phys, pp = world.inject_floor("BuildingA", "PC_A");     set_physical(pc_a["el"], phys, pp)
    phys, pp = world.inject_rack("BuildingB",  "Switch_B"); set_physical(sw_b["el"], phys, pp)
    phys, pp = world.inject_floor("BuildingB", "PC_B");     set_physical(pc_b["el"], phys, pp)

    # ── 4. Wire cables ───────────────────────────────────────────────────────
    def wire(links_el):
        build_link(links_el, router, "GigabitEthernet0/0/0", sw_a, "FastEthernet0/1")
        build_link(links_el, router, "GigabitEthernet0/0/1", sw_b, "FastEthernet0/1")
        build_link(links_el, sw_a,   "FastEthernet0/2",      pc_a, "FastEthernet0")
        build_link(links_el, sw_b,   "FastEthernet0/2",      pc_b, "FastEthernet0")
        build_link(links_el, sw_a,   "FastEthernet0/3",      srv,  "FastEthernet0")

    # ── 5. Generate ──────────────────────────────────────────────────────────
    generate(OUT_PKT, all_devices, world, wire)
    print("\nTopology: Router ──► Switch_A ──► PC_A")
    print("                └──► Switch_B ──► PC_B")
    print("          Switch_A ──► Server")
