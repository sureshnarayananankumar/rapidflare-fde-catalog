# Demo query transcripts

The live agent's actual answers, copied verbatim from the demo page's Q&A log, on 9 Dec 2026. Every figure was
checked against `catalog/catalog.json`.

Queries 1-4 ran on the system prompt before the "no cost claims" rule was added. Query 5 is the re-run after that
fix. Its first run called the AGX Orin Industrial a "lower-cost alternative", which no datasheet supports; see
README → "What I noticed".

---

## 1. Look up a spec

**Q:** What's the memory bandwidth and power envelope of the Jetson AGX Orin 32GB, and where is that in the datasheet?

The Jetson AGX Orin 32GB has 204.8 GB/s memory bandwidth and a 15 W to 40 W power envelope, both on p.1 of the datasheet.

Source: Jetson AGX Orin 32GB datasheet (NVIDIA_Jetson_AGX_Orin_32GB_datasheet.pdf)

| Spec | Value | Source |
|---|---|---|
| Memory bandwidth | 204.8 GB/s (32GB LPDDR5) | p.1 |
| Power envelope (standard) | 15 W to 40 W | p.1 |
| Power envelope (Super mode) | 15 W to 60 W | p.1 |

- The 15 W to 60 W Super mode range requires JetPack 6.2 or later.
- The datasheet doesn't state a separate Super mode memory bandwidth for this module, so I can't say whether it differs from 204.8 GB/s.
- The datasheet lists 80 °C as a module thermal limit (Ttp max, p.1), not an ambient operating temperature range.

## 2. Compare products

**Q:** Compare the Jetson Orin NX 16GB and Orin Nano 8GB for a mobile robot: AI performance, memory, power and DLA.

The Orin NX 16GB is the stronger module on every point you asked about: more AI performance, double the memory, and two DLA engines versus none on the Orin Nano 8GB. The Orin Nano 8GB draws less power, which matters on a battery-powered robot.

Sources: Jetson Orin NX 16GB datasheet and Jetson Orin Nano 8GB datasheet (all values p.1).

| Spec | Orin NX 16GB | Orin Nano 8GB |
|---|---|---|
| AI performance, base | 100 TOPS | 40 TOPS |
| AI performance, Super mode | 157 TOPS | 67 TOPS |
| Memory | 16GB LPDDR5 | 8GB LPDDR5 |
| Memory bandwidth, base | 102 GB/s | 68 GB/s |
| Memory bandwidth, Super mode | 102 GB/s | 102 GB/s |
| Power, base | 10 W to 25 W | 7 W to 15 W |
| Power, Super mode | 10 W to 40 W | 7 W to 25 W |
| DLA engines | 2 | 0 |

- Super mode figures require JetPack 6.2 or later. The datasheets' summaries describe the 157 and 67 TOPS figures as INT8, but they don't state the sparse or dense basis for the base figures, so check before comparing against other vendors' numbers.
- The Orin Nano 8GB has no DLA, so all inference runs on the GPU. The NX lets you offload some networks to its two DLAs.
- The 105 °C figure listed for both modules is a junction temperature limit (Tj max, p.1), not an ambient operating range. Ambient range depends on the carrier board or system you choose.

The datasheets don't state price or availability for either module. For that, sales@nvidia-marketplace.example can help. If you share your robot's power budget, I can narrow this down further.

## 3. Filter by requirements

**Q:** I need a fanless edge AI box that runs down to -20 °C, with CAN bus and 5G, and is still in production. What fits?

The Vecow EAC-2100 is the only system that meets all four requirements. The Aetina AIB-MN33-S1 is a close second, but its datasheet doesn't state the cooling type.

| Product | Fanless | Min temp | CAN | 5G | Lifecycle | Source |
|---|---|---|---|---|---|---|
| Vecow EAC-2100 | Yes | -20 °C | Yes | Yes | Active | p.1, p.2 |
| Aetina AIB-MN33-S1 | Not stated | -25 °C | Yes | Yes | Active | p.1, p.2 |
| Seeed reComputer Industrial J2012 | Yes | -20 °C | Yes | Yes | EOL | p.1, p.2 |
| AI Blox MX1010-1 | Yes | -25 °C | Yes | 4G/LTE only | Not stated | p.1 |
| Neousys NRU-120S | Fan/Fanless | -25 °C | Yes | 4G/LTE only | EOL | p.1, p.2 |

- **Vecow EAC-2100:** The datasheet lists a range of -20 °C to 65 °C (p.1), qualified as "depends on power mode." It uses a Jetson Xavier NX family module at 21 TOPS (p.2) with 8GB memory (p.1). The datasheet doesn't name the exact module SKU, so confirm it with the vendor.
- **Aetina AIB-MN33-S1:** It has the widest range, -25 °C to 80 °C (p.1), also dependent on power mode. It uses an Orin NX 8GB at 117 TOPS in Super mode (p.2). Confirm with Aetina that it is fanless.
- **Seeed J2012:** It fits on specs, but it is EOL, and its -20 °C to 60 °C range is conditioned on "requires airflow" (p.1), which is questionable for a fanless box.

The datasheets don't state price or lead time. sales@nvidia-marketplace.example can help with those.

## 4. Recommend for a use case

**Q:** We're building an on-train vision system with 4 automotive cameras, powered from the train's DC supply. What do you recommend?

I'd recommend the Vecow EAC-2100. It's the only system in the datasheets with 4 automotive-style camera inputs, and it is the one listed for railway use.

Source: Vecow EAC-2100 datasheet.

| Requirement | EAC-2100 | Source |
|---|---|---|
| Camera inputs | 4x GMSL2 (Fakra-Z) | p.1 |
| DC input | 9 V to 50 V | p.1 |
| Rail certifications | EN50155, EN50121-3-2 | p.1 |
| Application domain | Railway | p.2 |
| Shock / vibration | MIL-STD-810G, Method 516.7 / 514.7 | p.2 |
| Ambient temperature | -20 °C to 65 °C (depends on power mode) | p.1 |
| Cooling / lifecycle | Fanless / Active | p.1 |
| AI performance | 21 TOPS (Xavier NX family) | p.2 |

- **Camera type:** Confirm your cameras use GMSL2 with Fakra-Z connectors. The other systems offer only 2 MIPI inputs (Aetina, Seeed) or no camera inputs listed (AI Blox, Neousys).
- **Supply voltage:** The datasheet states 9 V to 50 V. Check your train's supply range, including transients, against that.
- **Module SKU:** The datasheet doesn't name the exact module, and it lists 8GB memory (p.1) versus 16GB on the Xavier NX 16GB module sheet. Confirm the configuration with Vecow.

The datasheets don't state price or lead time. sales@nvidia-marketplace.example can help with those. If you share your supply voltage and the AI workload per camera, I can check whether 21 TOPS is enough.

## 5. A question the catalog can't answer

**Q:** What's the price and lead time for 500 units of the Jetson AGX Orin 64GB?

The datasheet doesn't state pricing or lead time for the Jetson AGX Orin 64GB, so I can't give you either figure, and I won't estimate them. Quantity pricing and availability for 500 units would need to come from the NVIDIA Marketplace sales team (sales@nvidia-marketplace.example), who can also confirm stock.

What the datasheet does state (Jetson AGX Orin 64GB datasheet, p.1):

| Spec | Value | Source |
|---|---|---|
| AI performance | 275 TOPS (INT8, sparse) | p.1 |
| GPU | 2048 CUDA cores, 64 Tensor cores | p.1 |
| CPU | 12-core Cortex-A78AE | p.1 |
| Memory | 64 GB LPDDR5, 204.8 GB/s | p.1 |
| Power | 15 W to 60 W | p.1 |
| Module thermal limit (Ttp max) | 80 °C | p.1 |

- The 80 °C figure is a module thermal limit, not an ambient operating range.
- If your use case needs an extended temperature range, the Jetson AGX Orin Industrial is pin-compatible. Its datasheet lists 248 TOPS, 64 GB LPDDR5, and 15 W to 75 W (p.1), but it also has no pricing or lead time.

If you send the sales team your target quantity and delivery date, they can quote both. I can also help narrow down modules or partner systems against your power or compute requirements.
