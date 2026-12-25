"""Verified VTU 2022 Scheme (CBCS) ECE 5th Semester curriculum catalog.

Source verified against Visvesvaraya Technological University (vtu.ac.in) 2022 Scheme
structure for Electronics and Communication Engineering (Semester V).
Students on other schemes (e.g., 2021 / 2018) should confirm their applicable codes.
"""

from typing import Dict, List

VTU_SCHEME_LABEL = "VTU 2022 Scheme (CBCS)"
VTU_SCHEME_NOTE = (
    "Verified for VTU 2022 Scheme (CBCS). Confirm your course codes if your batch follows the 2021 or 2018 scheme."
)

VTU_ECE_5TH_SUBJECTS: List[Dict] = [
    {
        "code": "BEC502",
        "name": "Digital Signal Processing",
        "short_name": "DSP",
        "category": "IPCC",
        "credits": 4,
        "core": True,
        "color": "#1d4ed8",
        "description": "Core ECE subject covering discrete-time signals, DFT, FFT algorithms, and FIR/IIR digital filter design for exams and interviews.",
        "modules": [
            {"unit": "Module 1", "title": "Discrete-Time Signals and Systems & DTFT"},
            {"unit": "Module 2", "title": "Discrete Fourier Transform (DFT) & Properties"},
            {"unit": "Module 3", "title": "Fast Fourier Transform (FFT) Algorithms (DIT/DIF)"},
            {"unit": "Module 4", "title": "Design of Digital FIR Filters (Window Techniques)"},
            {"unit": "Module 5", "title": "Design of Digital IIR Filters (Butterworth, Impulse Invariant, BLT)"},
        ],
    },
    {
        "code": "BEC503",
        "name": "Digital Communication",
        "short_name": "DC",
        "category": "PCC",
        "credits": 4,
        "core": True,
        "color": "#0284c7",
        "description": "Essential ECE core subject covering bandpass digital modulation, matched filter detection, information theory, and error-control coding.",
        "modules": [
            {"unit": "Module 1", "title": "Bandpass Digital Modulation Systems (ASK, FSK, PSK, QPSK, QAM)"},
            {"unit": "Module 2", "title": "Detection and Estimation (Matched Filter & Correlation Receiver)"},
            {"unit": "Module 3", "title": "Information Theory & Source Coding (Entropy, Shannon-Fano, Huffman)"},
            {"unit": "Module 4", "title": "Error Control Coding — Linear Block Codes & Syndrome Decoding"},
            {"unit": "Module 5", "title": "Convolutional Codes & Viterbi Decoding Algorithm"},
        ],
    },
    {
        "code": "BECL504",
        "name": "Digital Communication Lab",
        "short_name": "DC Lab",
        "category": "PCCL",
        "credits": 1,
        "core": True,
        "color": "#4f46e5",
        "description": "Practical lab covering sampling theorem, PCM, digital modulation (ASK/FSK/PSK/QPSK), TDM, and error-control coding simulations.",
        "modules": [
            {"unit": "Lab Group 1", "title": "Sampling Theorem, PCM & Delta Modulation"},
            {"unit": "Lab Group 2", "title": "Digital Modulation & Demodulation (ASK, FSK, PSK, QPSK)"},
            {"unit": "Lab Group 3", "title": "TDM & Spread Spectrum / Error Control Coding"},
        ],
    },
    {
        "code": "BEC501",
        "name": "Technological Innovation and Management Entrepreneurship",
        "short_name": "TIME",
        "category": "HSMS",
        "credits": 3,
        "core": True,
        "color": "#0f766e",
        "description": "Management principles, innovation lifecycle, business models, feasibility studies, PERT/CPM, and Intellectual Property Rights (IPR).",
        "modules": [
            {"unit": "Module 1", "title": "Management Nature, Functions & Entrepreneurship Overview"},
            {"unit": "Module 2", "title": "Entrepreneurs, Creativity & Technology Innovation"},
            {"unit": "Module 3", "title": "Business Model Canvas, Design Thinking & Ideation"},
            {"unit": "Module 4", "title": "Feasibility Studies, Financing & Startup Support"},
            {"unit": "Module 5", "title": "Enterprise Project Management (PERT/CPM) & IPR"},
        ],
    },
    {
        "code": "BEC515A",
        "name": "Intelligent Systems and Machine Learning Algorithms",
        "short_name": "ISML (Elective)",
        "category": "PEC",
        "credits": 3,
        "core": False,
        "color": "#7c3aed",
        "description": "Professional Elective-I option under VTU 2022 Scheme.",
        "modules": [],
    },
    {
        "code": "BEC515B",
        "name": "Digital Switching and Finite Automata Theory",
        "short_name": "DSFA (Elective)",
        "category": "PEC",
        "credits": 3,
        "core": False,
        "color": "#7c3aed",
        "description": "Professional Elective-I option under VTU 2022 Scheme.",
        "modules": [],
    },
    {
        "code": "BEC515C",
        "name": "Data Structure using C++",
        "short_name": "DS C++ (Elective)",
        "category": "PEC",
        "credits": 3,
        "core": False,
        "color": "#7c3aed",
        "description": "Professional Elective-I option under VTU 2022 Scheme (useful for placements).",
        "modules": [],
    },
    {
        "code": "BEC515D",
        "name": "Satellite and Optical Communication",
        "short_name": "SOC (Elective)",
        "category": "PEC",
        "credits": 3,
        "core": False,
        "color": "#7c3aed",
        "description": "Professional Elective-I option under VTU 2022 Scheme.",
        "modules": [],
    },
    {
        "code": "BRMK557",
        "name": "Research Methodology and IPR",
        "short_name": "RM & IPR",
        "category": "AEC",
        "credits": 2,
        "core": False,
        "color": "#334155",
        "description": "VTU 2022 Scheme Research Methodology and Intellectual Property Rights course.",
        "modules": [],
    },
    {
        "code": "BESK508",
        "name": "Environmental Studies",
        "short_name": "EVS",
        "category": "AEC",
        "credits": 1,
        "core": False,
        "color": "#15803d",
        "description": "VTU 2022 Scheme Environmental Studies mandatory course.",
        "modules": [],
    },
]
