"""Metadata-only fixtures; no actual certified theorem or compiler execution."""
import unittest
import resolve as r

A,B,C,D,E,F=("a"*64,"b"*64,"c"*64,"d"*64,"e"*64,"f"*64)
class ResolverTests(unittest.TestCase):
    def fixture(self):
        p=lambda h,m,deps:dict(bundle_sha256=h,compatibility_sha256=C,
            manifest_sha256=D,evidence_record_sha256=E,dependencies=deps,
            modules={m:F},eligible_for_reuse=True,revoked=False)
        d=dict(id=D,qualified_name="Supply.bridge",module="Supply.Bridge",
               kind="UNCONDITIONAL_BRIDGE",type_sha256=E,package_sha256=B,
               interface_id=None,interface_version=None,exact_type="P -> Q",
               tags=["fixture"],eligible_for_reuse=True)
        return dict(schema="spinal-theorem-catalog-v1",revision=1,
                    packages=[p(A,"Supply.Interfaces",[]),
                              p(B,"Supply.Bridge",[A])],declarations=[d])
    def solve(self,c,allow=None,foundation=None):
        return r.resolve(c,r.digest(c),C,[D],[A,B] if allow is None else allow,
                         {} if foundation is None else foundation,{},[])
    def test_order(self):
        x=self.solve(self.fixture())["lock"]
        self.assertEqual(x["packages_in_dependency_order"],[A,B])
        self.assertEqual(x["imports"],["Supply.Bridge"])
        self.assertFalse(x["proof_evidence"])
    def test_acl(self):
        with self.assertRaisesRegex(ValueError,"PACKAGE_NOT_AUTHORIZED"):
            self.solve(self.fixture(),[B])
    def test_revoked(self):
        c=self.fixture();c["packages"][0]["revoked"]=True
        with self.assertRaisesRegex(ValueError,"PACKAGE_NOT_ELIGIBLE"):
            self.solve(c)
    def test_incompatible(self):
        c=self.fixture();c["packages"][0]["compatibility_sha256"]=D
        with self.assertRaisesRegex(ValueError,"INCOMPATIBLE_PACKAGE"):
            self.solve(c)
    def test_cycle(self):
        c=self.fixture();c["packages"][0]["dependencies"]=[B]
        with self.assertRaisesRegex(ValueError,"PACKAGE_DEPENDENCY_CYCLE"):
            self.solve(c)
    def test_shadow(self):
        with self.assertRaisesRegex(ValueError,"DUPLICATE_MODULE_OWNER"):
            self.solve(self.fixture(),foundation={"Supply.Bridge":F})
    def test_unknown_evidence(self):
        c=self.fixture();c["declarations"][0]["eligible_for_reuse"]=False
        with self.assertRaisesRegex(ValueError,"DECLARATION_NOT_ELIGIBLE"):
            self.solve(c)
    def test_snapshot(self):
        with self.assertRaisesRegex(ValueError,"CATALOG_DIGEST_MISMATCH"):
            r.index(self.fixture(),"0"*64)

if __name__=="__main__":
    unittest.main()
