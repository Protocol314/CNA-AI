"""Immutable scenario inputs shared by both readers. No rule execution."""
# Each string names a separate branch. Stages and months represent certified
# external boundaries, never ticks invented by a player or by a combat roll.
LINKED = {"delay":("unguarded",0,[("MONTH",[])]),
          "training":("recover",0,[("MONTH",[])]),
          "dry":("shortage",0,[("STAGE",[False]),("STAGE",[True])])}

# Long clear corridor for isolated distance, convoy and recapture tests.
# There is no artificial extension of the P2-N map in any guard episode.
CORRIDOR = [["q"+str(i),i,0] for i in range(8)]
REMOTE = {
    "route":(11,[("WALK",["q1"]),("WALK",["q2"]),("WALK",["q3"]),("WALK",["q4"]),
                 ("STAGE",[False]),("WALK",["q5"]),("WALK",["q6"]),("WALK",["q7"]),("MONTH",[])]),
    "recapture":(12,[("WALK",["q1"]),("STAGE",[True]),("ENTRY",["q1"])]),
    "exhausted":(1,[("STAGE",[False])]),
    "city":(10,[("WALK",["q1"]),("CITY",["q1"]),("MONTH",[])]),
}
