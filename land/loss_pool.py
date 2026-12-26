"""BV. Owner distributions for a single defender pool with unequal shortfalls."""
from itertools import product

from .kernel import integer, require, token


def allocations(toe,rate,missed,increment,up):
    """Generate bounded loss vectors, including all largest remainder cutoff ties."""
    require(type(toe) is dict and type(missed) is dict and toe.keys() == missed.keys()
            and 1 <= len(toe) <= 3 and integer(rate) and integer(increment)
            and type(up) is bool and all(token(k) and integer(n,1) and n <= 48
            and integer(missed[k]) and missed[k] <= 3 for k,n in toe.items()),"BV_POOL")
    require(all(rate+n*increment <= 100 for n in missed.values()),"UNRESOLVED_LOSS_CEILING")
    base = sum(toe.values())*rate+(99 if up else 0)
    extra = {k:toe[k]*missed[k]*increment for k in toe}
    due = (base+sum(extra.values()))//100
    floor,tied,left = dict.fromkeys(toe,0),set(),0
    if len(set(missed.values())) > 1:
        floor = {k:x//100 for k,x in extra.items()}
        left = due - base//100 - sum(floor.values())
        if left:
            ordered = sorted((x%100 for x in extra.values()),reverse=True)
            cutoff = ordered[left-1]
            require(cutoff > 0,"UNRESOLVED_BV_TIE")
            for k,x in extra.items():
                if x%100 > cutoff:
                    floor[k] += 1
                    left -= 1
                elif x%100 == cutoff:
                    tied.add(k)
    *keys,last = sorted(toe)
    for part in product(*(range(floor[k],min(toe[k],due)+1) for k in keys)):
        rest = due-sum(part)
        if floor[last] <= rest <= toe[last]:
            row = dict(zip(keys,part,strict=True)) | {last:rest}
            if sum(row[k] > floor[k] for k in tied) >= left:
                yield {k:n for k,n in row.items() if n}
