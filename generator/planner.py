from .explicit import explicit
from .model import Model
from .regional import regional
from .review import review
from .spec import parse


def plan(document):
    model = Model(parse(document))
    if model.s.services:
        explicit(model)
    elif model.s.topology.preset == "regional-checkout":
        regional(model)
    else:
        review(model)
    return model.finalize()
