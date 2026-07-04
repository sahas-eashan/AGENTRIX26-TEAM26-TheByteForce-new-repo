import sigiriya from "@/assets/sigiriya.jpg";
import ellaTrain from "@/assets/ella-train.jpg";
import yala from "@/assets/yala-leopard.jpg";
import galle from "@/assets/galle.jpg";
import kandy from "@/assets/kandy-temple.jpg";
import mirissa from "@/assets/mirissa.jpg";

export const heroImages = { sigiriya, ellaTrain, yala, galle, kandy, mirissa };

export const monsoonAlerts = [
  {
    region: "South-West Coast",
    status: "Wet season ending",
    level: "watch" as const,
    until: "End May",
  },
  {
    region: "East Coast (Trinco/Arugam)",
    status: "Best swell window",
    level: "good" as const,
    until: "Sep",
  },
  {
    region: "Hill Country",
    status: "Cool & misty mornings",
    level: "good" as const,
    until: "Mar",
  },
  {
    region: "Cultural Triangle",
    status: "Heat advisory midday",
    level: "watch" as const,
    until: "Apr",
  },
];

export const liveDisruptions = [
  {
    id: 1,
    type: "Rail",
    title: "Kandy–Ella line — 40 min delay",
    detail:
      "Signal fault near Hatton. Replanner suggests Peradeniya → Nuwara Eliya by van, rejoin train at Nanu Oya.",
    severity: "warn" as const,
    time: "12 min ago",
  },
  {
    id: 2,
    type: "Weather",
    title: "Thunderstorms forecast — Galle 16:00",
    detail:
      "Move Fort ramparts walk to morning; swap evening slot to Jungle Beach indoor cafés.",
    severity: "info" as const,
    time: "1 h ago",
  },
  {
    id: 3,
    type: "Park",
    title: "Yala Block 1 — early closure",
    detail:
      "Leopard sighting protocol. Block 5 remains open with licensed jeeps; Replanner has rebooked.",
    severity: "ok" as const,
    time: "3 h ago",
  },
];

export const upcomingTrips = [
  {
    tag: "Cultural Triangle",
    destination: "Sigiriya & Polonnaruwa",
    dates: "5 – 8 Jul",
    guests: 4,
    image: sigiriya,
  },
  {
    tag: "Hill Country Rail",
    destination: "Kandy → Ella",
    dates: "9 – 12 Jul",
    guests: 2,
    image: ellaTrain,
  },
  {
    tag: "South Coast",
    destination: "Galle & Mirissa",
    dates: "13 – 17 Jul",
    guests: 2,
    image: galle,
  },
];

export const recentBookings = [
  {
    name: "Hannah Müller",
    package: "Cultural Triangle",
    duration: "4D3N",
    date: "2 – 5 Jul",
    price: 540,
    status: "Confirmed",
  },
  {
    name: "Diego Alvarez",
    package: "Tea Country Rail",
    duration: "3D2N",
    date: "9 – 11 Jul",
    price: 380,
    status: "Pending",
  },
  {
    name: "Yuki Tanaka",
    package: "Yala Safari",
    duration: "2D1N",
    date: "12 – 13 Jul",
    price: 210,
    status: "Confirmed",
  },
  {
    name: "Aisha Rahman",
    package: "South Coast Escape",
    duration: "5D4N",
    date: "15 – 19 Jul",
    price: 720,
    status: "Confirmed",
  },
  {
    name: "Liam O'Connor",
    package: "Round Sri Lanka",
    duration: "10D9N",
    date: "20 – 29 Jul",
    price: 1850,
    status: "Pending",
  },
];

export const revenueData = [
  { day: "Sun", value: 420 },
  { day: "Mon", value: 380 },
  { day: "Tue", value: 540 },
  { day: "Wed", value: 720 },
  { day: "Thu", value: 610 },
  { day: "Fri", value: 690 },
  { day: "Sat", value: 820 },
];

export const topRegions = [
  { name: "Cultural Triangle", pct: 32, color: "oklch(0.62 0.18 245)" },
  { name: "Hill Country", pct: 26, color: "oklch(0.7 0.14 165)" },
  { name: "South Coast", pct: 24, color: "oklch(0.75 0.14 60)" },
  { name: "East Coast", pct: 18, color: "oklch(0.65 0.18 25)" },
];
