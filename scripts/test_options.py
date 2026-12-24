import unittest
from options import assess


def option(name, *burden, checks=None):
    return dict(name=name, burden=list(burden), checks={"A":"Verify A"} if checks is None else checks)


class Options(unittest.TestCase):
    def setUp(self):
        self.plan = dict(cases=["A"], options=[option("paper", 2,0,1)])

    def test_ties_and_tradeoffs(self):
        self.plan["options"].extend([option("tie",2,0,1), option("app",1,1,1), option("costly",3,1,1)])
        report = assess(self.plan)
        self.assertEqual(report["shortlist"], ["paper","tie","app"])
        self.assertEqual(report["dominated_by"]["costly"], ["paper","tie","app"])

    def test_incomplete_never_wins(self):
        self.plan["options"].append(option("shortcut",0,0,0,checks={}))
        self.assertEqual(assess(self.plan)["shortlist"], ["paper"])
        self.plan["cases"].append("B")
        self.assertEqual(assess(self.plan)["shortlist"], [])

    def test_invalid(self):
        for extra in [option("paper",1,1,1),option("other",-1,1,1),option("bad",True,0,0),
                      option("bad",1,1,1,checks={"B":"test"}),option("blank",0,0,0,checks={"A":" "})]:
            with self.assertRaises(ValueError):
                assess(dict(cases=["A"], options=self.plan["options"]+[extra]))
        self.plan["cases"].append("A")
        with self.assertRaises(ValueError):
            assess(self.plan)
