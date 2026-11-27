import unittest
from IR.ir import Instruction, FunctionIR
from IR.optimizer import constant_folding, algebraic_simplification, dead_code_elimination
from IR.register_allocator import greedy_color

class IRTests(unittest.TestCase):
    def test_constant_folding(self):
        code=[Instruction("const","%a",(2,)),Instruction("const","%b",(3,)),Instruction("+","%c",("%a","%b"))]
        folded=constant_folding([Instruction("+","%x",(2,3))])
        self.assertEqual(folded[0].args,(5,))
    def test_algebraic(self):
        code=algebraic_simplification([Instruction("+","%x",("%a",0))])
        self.assertEqual(code[0].op,"move")
    def test_dce(self):
        code=[Instruction("const","%a",(1,)),Instruction("return",args=("%a",))]
        self.assertEqual(len(dead_code_elimination(code)),2)
    def test_coloring(self):
        colors=greedy_color({"a":{"b"},"b":{"a"}})
        self.assertNotEqual(colors["a"],colors["b"])

if __name__=="__main__": unittest.main()
