"""The catalog schema: which datasheet attribute goes to which catalog column,
how its value is parsed, and what it means.

Each entry: datasheet attribute label -> Field(column, kind, unit, group, description)

kinds
  int / float   one number, units stripped ("2,048" -> 2048, "204.8" -> 204.8)
  range         "15–60 W" -> two columns <column>_min and <column>_max
  temp          "-25 °C" -> number in °C
  bool          "Yes"/"No" -> True/False
  gbe           "1GbE"/"25GbE" -> number in Gb/s
  dims          "115 × 41 × 227.2 mm" -> <column>_l/_w/_h in mm
  weight        "2,700 g" -> number in grams
  text          kept as written
  list          comma separated -> kept as "A; B; C" (filterable with contains)

Adding a new attribute for a new vendor = one line here.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Field:
    column: str
    kind: str
    unit: str
    group: str
    description: str


F = Field
SCHEMA: dict[str, Field] = {
    # Identity / compatibility
    "Device Type": F("product_type", "text", "", "Identity", "System-on-Module, Developer Kit, Board Kit, or Edge AI System (partner box)"),
    "Manufacturer": F("manufacturer", "text", "", "Identity", "Company that makes the product"),
    "Product Line": F("product_line", "text", "", "Identity", "Vendor product line or series"),
    "Lifecycle Status": F("lifecycle_status", "text", "", "Identity", "Active or EOL (end of life)"),
    "Compute Platforms": F("platform", "text", "", "Identity", "NVIDIA Jetson or NVIDIA IGX"),
    "Compute Module Families": F("module_family", "list", "", "Identity", "Jetson/IGX module family the product is built on"),
    "Compute Modules": F("compute_module", "text", "", "Identity", "Exact module SKU inside a partner system"),
    "SDK Support": F("sdk_support", "text", "", "Identity", "JetPack version listed on the datasheet"),
    # Compute
    "GPU Architecture": F("gpu_architecture", "text", "", "Compute", "Maxwell, Pascal, Volta, Ampere, Blackwell"),
    "GPU CUDA Cores": F("cuda_cores", "int", "cores", "Compute", "GPU CUDA cores"),
    "Tensor Cores": F("tensor_cores", "int", "cores", "Compute", "GPU Tensor cores"),
    "CPU Cores": F("cpu_cores", "int", "cores", "Compute", "CPU cores"),
    "NVDLA Engines": F("nvdla_engines", "int", "engines", "Compute", "Deep Learning Accelerator engines"),
    # Performance
    "Max AI Performance (TOPS)": F("ai_tops", "float", "TOPS", "Performance", "Max AI performance as stated (see ai_tops_basis - not always comparable)"),
    "AI Performance Basis": F("ai_tops_basis", "text", "", "Performance", "How the TOPS figure was measured (INT8 sparse/dense)"),
    "Max AI Performance, Super mode (TOPS)": F("ai_tops_super", "float", "TOPS", "Performance", "AI performance in Super mode (JetPack 6.2+)"),
    "Max FP4 AI Performance (TFLOPS)": F("fp4_tflops", "float", "TFLOPS", "Performance", "FP4 AI performance (Blackwell / Thor), sparse"),
    "Max FP32 TFLOPS": F("fp32_tflops", "float", "TFLOPS", "Performance", "GPU FP32 throughput"),
    "Max FP32 TFLOPS, Super mode": F("fp32_tflops_super", "float", "TFLOPS", "Performance", "GPU FP32 throughput in Super mode"),
    # Memory / storage
    "Memory": F("memory_gb", "float", "GB", "Memory", "System memory"),
    "Memory Type": F("memory_type", "text", "", "Memory", "LPDDR4 / LPDDR4x / LPDDR5 / LPDDR5X"),
    "Memory Bandwidth (GB/s)": F("memory_bw_gbps", "float", "GB/s", "Memory", "Memory bandwidth"),
    "Memory Bandwidth, Super mode (GB/s)": F("memory_bw_super_gbps", "float", "GB/s", "Memory", "Memory bandwidth in Super mode"),
    "Onboard Storage": F("storage_gb", "float", "GB", "Memory", "Onboard storage (eMMC / NVMe)"),
    '2.5" Drive Bays': F("drive_bays_2_5in", "int", "bays", "Memory", '2.5" drive bays'),
    # Power
    "Power Envelope": F("power_w", "range", "W", "Power", "Module power modes (min-max)"),
    "Power Envelope, Super mode": F("power_super_w", "range", "W", "Power", "Power modes with Super mode enabled"),
    "Max Power Consumption": F("max_power_consumption_w", "float", "W", "Power", "Max system power draw"),
    "Power Input": F("power_input_v", "range", "V", "Power", "DC input voltage range"),
    "PoE Standard": F("poe_standard", "text", "", "Power", "802.3af (15.4 W/port) or 802.3at (30 W/port)"),
    "PoE Total Power Budget (W)": F("poe_budget_w", "float", "W", "Power", "Total PoE power available"),
    # Thermal / environment
    "Min Operating Temp (device)": F("op_temp_min_c", "temp", "°C", "Environment", "Min ambient operating temperature of the device"),
    "Max Operating Temp (device)": F("op_temp_max_c", "temp", "°C", "Environment", "Max ambient operating temperature of the device"),
    "Operating Temp Condition": F("op_temp_condition", "text", "", "Environment", "Conditions attached to the temperature range"),
    "Module Max TTP Temperature": F("module_ttp_max_c", "temp", "°C", "Environment", "Module thermal transfer plate limit (NOT ambient)"),
    "Module Max Junction Temperature": F("module_tj_max_c", "temp", "°C", "Environment", "Module junction temperature limit (NOT ambient)"),
    "Cooling": F("cooling", "text", "", "Environment", "Fanless / Fan"),
    "Humidity Rating": F("humidity", "text", "", "Environment", "Humidity rating"),
    "IP Rating": F("ip_rating", "text", "", "Environment", "Ingress protection"),
    "Shock Rating": F("shock_rating", "text", "", "Environment", "Shock test standard / level"),
    "Vibration Rating": F("vibration_rating", "text", "", "Environment", "Vibration test standard / level"),
    # I/O
    "Ethernet Ports": F("ethernet_ports", "int", "ports", "I/O", "Ethernet ports"),
    "Max Ethernet Speed": F("max_ethernet_gbps", "gbe", "Gb/s", "I/O", "Fastest Ethernet port"),
    "SFP/QSFP Ports": F("sfp_qsfp_ports", "int", "ports", "I/O", "SFP/QSFP cages"),
    "PoE": F("has_poe", "bool", "", "I/O", "Power over Ethernet output"),
    "PoE Port Count": F("poe_ports", "int", "ports", "I/O", "PoE ports"),
    "USB Ports": F("usb_ports", "int", "ports", "I/O", "USB ports"),
    "HDMI": F("has_hdmi", "bool", "", "I/O", "HDMI output"),
    "DisplayPort": F("has_displayport", "bool", "", "I/O", "DisplayPort output"),
    "CAN Bus": F("has_can", "bool", "", "I/O", "CAN bus"),
    "CAN Port Count": F("can_ports", "int", "ports", "I/O", "CAN ports"),
    "Serial COM": F("has_serial", "bool", "", "I/O", "RS-232/422/485 serial"),
    "Serial Port Count": F("serial_ports", "int", "ports", "I/O", "Serial ports"),
    "Digital IO": F("has_dio", "bool", "", "I/O", "Digital I/O"),
    "Digital I/O Channels (Total)": F("dio_channels", "int", "ch", "I/O", "Total digital I/O channels"),
    "Digital Input Channels": F("di_channels", "int", "ch", "I/O", "Digital input channels"),
    "Digital Output Channels": F("do_channels", "int", "ch", "I/O", "Digital output channels"),
    "MIPI Camera Inputs": F("mipi_camera_inputs", "int", "inputs", "I/O", "MIPI CSI-2 camera inputs"),
    "GMSL Camera Inputs": F("gmsl_camera_inputs", "int", "inputs", "I/O", "GMSL (automotive) camera inputs"),
    "M.2 Slot": F("has_m2", "bool", "", "I/O", "M.2 expansion"),
    "M.2 Slot Count": F("m2_slots", "int", "slots", "I/O", "M.2 slots"),
    "M.2 Slots (Key / Size)": F("m2_keys", "list", "", "I/O", "M.2 key and size per slot"),
    "mPCIe": F("has_mpcie", "bool", "", "I/O", "Mini-PCIe expansion"),
    "Mini-PCIe Slot Count": F("mpcie_slots", "int", "slots", "I/O", "Mini-PCIe slots"),
    "PCIe Max Generation": F("pcie_gen", "int", "gen", "I/O", "Highest PCIe generation"),
    "SIM Slot": F("has_sim", "bool", "", "I/O", "SIM slot for cellular"),
    "SD/TF Card": F("has_sd", "bool", "", "I/O", "SD / microSD slot"),
    "WiFi/Bluetooth": F("has_wifi_bt", "bool", "", "I/O", "Wi-Fi / Bluetooth"),
    "Cellular": F("cellular", "text", "", "I/O", "4G/LTE or 5G"),
    # Mechanical
    "Form Factor": F("form_factor", "text", "", "Mechanical", "Module connector and size"),
    "Dimensions": F("dims_mm", "dims", "mm", "Mechanical", "Outer dimensions as listed (L x W x H)"),
    "Weight": F("weight_g", "weight", "g", "Mechanical", "Weight"),
    "Mounting Type": F("mounting", "list", "", "Mechanical", "Mounting options"),
    # Compliance / market
    "Certifications": F("certifications", "list", "", "Compliance", "Certifications and test standards"),
    "Application Domains": F("application_domains", "list", "", "Compliance", "Target domains named on the sheet"),
    "Marketplace Listings": F("marketplace_listings", "list", "", "Compliance", "Marketplace listings"),
    "Partner Programs": F("partner_programs", "list", "", "Compliance", "NVIDIA partner programs"),
}

# Columns that only come from the summary paragraph or are derived. They are
# not in the spec tables, so they are declared here for the data dictionary.
EXTRA_COLUMNS: dict[str, Field] = {
    "product_id": F("product_id", "text", "", "Identity", "Stable id (from the file name)"),
    "product_name": F("product_name", "text", "", "Identity", "Product name (datasheet title)"),
    "price_usd": F("price_usd", "float", "USD", "Commercial", "List price, only when the datasheet states one (summary)"),
    "lifecycle_until": F("lifecycle_until", "int", "year", "Identity", "Guaranteed availability until (summary)"),
    "fp16_tflops": F("fp16_tflops", "float", "TFLOPS", "Performance", "FP16 throughput, older modules only (summary)"),
    "summary": F("summary", "text", "", "Identity", "Datasheet summary paragraph, verbatim"),
    "source_file": F("source_file", "text", "", "Provenance", "Datasheet the row came from"),
}

# Order of groups in the wide sheet.
GROUP_ORDER = ["Identity", "Commercial", "Compute", "Performance", "Memory", "Power",
               "Environment", "I/O", "Mechanical", "Compliance", "Provenance"]
