"""Host-selected fixture inputs. Explicit split overrides only for shared."""
# seed, primary left, second left, second right, occupied merge, early support
CASES = {
    "shared": (17,6,6,6,False,""),
    "bottleneck": (624,6,6,6,True,""),
    "open": (624,6,6,6,False,""),
    "linked": (3,6,6,6,False,""),
    "capture": (30,6,6,6,False,""),
    "support": (0,6,6,6,False,"b"),
    "right": (0,6,6,6,False,"c"),
    "discount": (17,6,0,0,False,"b"),
    "withheld": (17,6,0,0,False,""),
    "asymmetric": (17,1,12,0,False,""),
}
PINNED = {"pin_x":"b","pin_y":"c"}
TARGETS = {"x":"b","y":"c"}
