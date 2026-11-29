"""Conversion of Supremica files (supremica_to_deslab).

tests/data/supremica has the Supremica modules (.wmod) of the course and
two kinds of results of Waters/Supremica IDE 2.7.1 for them:

- compiled/*.wdes: the module compiled by the ModuleCompiler of Waters,
  without optimisation, which gives each component as Supremica uses it.
  maquina2buffer.wmod and maquina_buffer_maquina.wmod are refused by
  Supremica (a specification without initial state and three edges
  without events); their compiled files are those of copies without
  these parts.
- synth/*.wdes: the monolithic supervisor of `wcheck -mono -synth -o`
  (controllable and nonblocking) for the plants and specifications of
  the module (for Maquina_simple_2025 only Maquina1, Maquina2 and E12).
  For maquina_buffer_maquina Supremica finds no supervisor.
"""
import doctest
import json
import os
import warnings
from functools import reduce

import pytest
import deslab
from deslab import *

DATA = os.path.join(os.path.dirname(__file__), 'data', 'supremica')
MODULES = ['bote_hombre_cabra_lobo_repollo_2025-2', 'maquina2buffer', 'MaquinaBufferMaquina2025-2',
           'maquina_buffer_maquina', 'Maquina_simple_2025']
SYNTH_COMPONENTS = {'Maquina_simple_2025': ['Maquina1', 'Maquina2', 'E12']}

HEADER = ('<?xml version="1.0" encoding="UTF-8"?>\n<Module xmlns="http://waters.sourceforge.net/xsd/module" '
          'xmlns:B="http://waters.sourceforge.net/xsd/base" Name="test">\n')


def convert(path, **kwargs):
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', SupremicaWarning)
        return supremica_to_deslab(path, **kwargs)


def module(tmp_path, body):
    path = tmp_path / 'test.wmod'
    path.write_text(HEADER + body + '</Module>\n')
    return str(path)


def transitions(A):
    return {(x, e, y) for x, y, e in A.Graph.edges(keys=True)}


@pytest.mark.parametrize('name', MODULES)
def test_components_are_those_of_the_supremica_compiler(name):
    G_list, SPEC_list, SUP_list = convert(os.path.join(DATA, name + '.wmod'))
    mine = [A for A in G_list + SPEC_list + SUP_list if not A.empty]
    compiled = {A.name: A for A in sum(convert(os.path.join(DATA, 'compiled', name + '.wdes')), [])}
    assert [A.name for A in mine] == list(compiled)
    for A in mine:
        B = compiled[A.name]
        assert are_automataequal(A, B), A.name
        assert (A.Sigcon, A.Sigobs, A.type) == (B.Sigcon, B.Sigobs, B.type), A.name


def supremica_plant(G, specs):
    """In Supremica an event of a specification that no plant has is
    always possible in the plant"""
    extra = reduce(frozenset.union, [E.Sigma for E in specs], frozenset()) - G.Sigma
    if not extra:
        return G
    Sigcon = reduce(frozenset.union, [E.Sigcon for E in specs], frozenset()) & extra
    return G // fsa([0], extra, [(0, e, 0) for e in extra], [0], [0], Sigcon=Sigcon)


@pytest.mark.parametrize('name', MODULES)
def test_supervisor_is_the_one_of_supremica(name):
    G_list, SPEC_list, _ = convert(os.path.join(DATA, name + '.wmod'))
    keep = SYNTH_COMPONENTS.get(name)
    if keep:
        G_list = [A for A in G_list if A.name in keep]
        SPEC_list = [A for A in SPEC_list if A.name in keep]
    SPEC_list = [E for E in SPEC_list if not E.empty]
    G = supremica_plant(reduce(lambda A, B: A // B, G_list), SPEC_list)
    K = supcontrollable(reduce(lambda A, B: A // B, SPEC_list, G), G)
    path = os.path.join(DATA, 'synth', name + '.wdes')
    if not os.path.exists(path):
        assert K.empty
        return
    _, _, (SUP,) = convert(path)
    assert SUP.type == 'supervisor'
    assert are_isomorphic(K, SUP)
    assert iscontrollable(SUP, G) and nonconflict(SUP, allevents(SUP))


def test_automata_stored_in_maquina_simple():
    path = os.path.join(DATA, 'Maquina_simple_2025.wmod')
    with pytest.warns(SupremicaWarning, match=r"forbidden states \['B2.O1.D1', 'B2.O1.O1'\]"):
        (M1, M2, P), (E12,), (SUP,) = supremica_to_deslab(path)
    assert [A.type for A in (M1, P, E12, SUP)] == ['plant', 'plant', 'specification', 'supervisor']
    assert M1.Sigcon == {'s1'} and M1.Sigma == {'s1', 'e1'}
    assert are_isomorphic(P, E12 // M1 // M2)
    assert are_isomorphic(SUP, supcontrollable(M1 // M2 // E12, M1 // M2))
    (_, _, P_allowed), _, _ = supremica_to_deslab(path, forbidden='remove')
    assert P_allowed.X == P.X - {'B2.O1.D1', 'B2.O1.O1'}
    assert are_automataequal(P_allowed, SUP)


def test_files_refused_by_supremica():
    path = os.path.join(DATA, 'maquina2buffer.wmod')
    with pytest.warns(SupremicaWarning, match="'PrioritizeRepairOfMachine2' has no initial state"):
        G_list, (Buffer, Prioritize), SUP_list = supremica_to_deslab(path)
    assert Prioritize.empty and Prioritize.name == 'PrioritizeRepairOfMachine2'
    assert [A.name for A in G_list] == ['Machine2', 'Machine1'] and SUP_list == []
    path = os.path.join(DATA, 'maquina_buffer_maquina.wmod')
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always')
        (_, Machine1), _, _ = supremica_to_deslab(path)
    assert [str(w.message) for w in caught] == [
        "edge from %s to %s of 'Machine1' has no events and is left out" % edge
        for edge in [('C', 'D'), ('O', 'C'), ('O', 'D')]]
    assert transitions(Machine1) == {('D', 's1', 'O')} and Machine1.X == {'C', 'D', 'O'}


EVENTS = '''<EventDeclList>
<EventDecl Kind="PROPOSITION" Name=":accepting"/>
<EventDecl Kind="PROPOSITION" Name=":forbidden"/>
<EventDecl Kind="CONTROLLABLE" Name="a"/>
<EventDecl Kind="UNCONTROLLABLE" Name="b" Observable="false"/>
<EventDecl Kind="CONTROLLABLE" Name="s">
<RangeList><BinaryExpression Operator=".."><IntConstant Value="1"/><IntConstant Value="2"/></BinaryExpression></RangeList>
</EventDecl>
</EventDeclList>
<EventAliasList>
<EventAlias Name="AB"><EventListExpression><EventList>
<SimpleIdentifier Name="a"/><SimpleIdentifier Name="b"/>
</EventList></EventListExpression></EventAlias>
</EventAliasList>
'''

# the same module is compiled by Supremica to FEATURES_DES
FEATURES = EVENTS + '''<ComponentList>
<SimpleComponent Kind="PLANT" Name="P"><Graph><NodeList>
<SimpleNode Initial="true" Name="q0"><EventList><SimpleIdentifier Name=":accepting"/></EventList></SimpleNode>
<SimpleNode Name="q1"/>
<SimpleNode Name="q2"><EventList><SimpleIdentifier Name=":forbidden"/></EventList></SimpleNode>
</NodeList><EdgeList>
<Edge Source="q0" Target="q1"><LabelBlock><SimpleIdentifier Name="AB"/></LabelBlock></Edge>
<Edge Source="q1" Target="q0"><LabelBlock><IndexedIdentifier Name="s"><IntConstant Value="1"/></IndexedIdentifier>
<IndexedIdentifier Name="s"><IntConstant Value="2"/></IndexedIdentifier></LabelBlock></Edge>
<Edge Source="q1" Target="q2"><LabelBlock><SimpleIdentifier Name="b"/></LabelBlock></Edge>
</EdgeList></Graph></SimpleComponent>
<SimpleComponent Kind="SPEC" Name="E"><Graph>
<LabelBlock><SimpleIdentifier Name=":accepting"/><IndexedIdentifier Name="s"><IntConstant Value="2"/></IndexedIdentifier></LabelBlock>
<NodeList><SimpleNode Initial="true" Name="e0"/></NodeList>
<EdgeList><Edge Source="e0" Target="e0"><LabelBlock><SimpleIdentifier Name="a"/></LabelBlock></Edge></EdgeList>
</Graph></SimpleComponent>
<SimpleComponent Kind="SPEC" Name="F"><Graph><NodeList>
<SimpleNode Initial="true" Name="f0"/><SimpleNode Name="f1"/>
</NodeList><EdgeList>
<Edge Source="f0" Target="f1"><LabelBlock><SimpleIdentifier Name="a"/></LabelBlock></Edge>
</EdgeList></Graph></SimpleComponent>
</ComponentList>
'''

FEATURES_DES = '''<?xml version="1.0" encoding="UTF-8"?>
<ProductDES xmlns="http://waters.sourceforge.net/xsd/des" xmlns:B="http://waters.sourceforge.net/xsd/base" Name="test">
<EventList>
<Event Kind="PROPOSITION" Name=":accepting"/><Event Kind="PROPOSITION" Name=":forbidden"/>
<Event Kind="CONTROLLABLE" Name="a"/><Event Kind="UNCONTROLLABLE" Observable="false" Name="b"/>
<Event Kind="CONTROLLABLE" Name="s[1]"/><Event Kind="CONTROLLABLE" Name="s[2]"/>
</EventList>
<AutomataList>
<Automaton Kind="PLANT" Name="P">
<EventRefList><EventRef Name=":accepting"/><EventRef Name=":forbidden"/><EventRef Name="a"/>
<EventRef Name="b"/><EventRef Name="s[1]"/><EventRef Name="s[2]"/></EventRefList>
<StateList>
<State Initial="true" Name="q0"><EventRefList><EventRef Name=":accepting"/></EventRefList></State>
<State Name="q1"/>
<State Name="q2"><EventRefList><EventRef Name=":forbidden"/></EventRefList></State>
</StateList>
<TransitionList>
<Transition Source="q0" Event="a" Target="q1"/><Transition Source="q0" Event="b" Target="q1"/>
<Transition Source="q1" Event="s[1]" Target="q0"/><Transition Source="q1" Event="s[2]" Target="q0"/>
<Transition Source="q1" Event="b" Target="q2"/>
</TransitionList>
</Automaton>
<Automaton Kind="SPEC" Name="E">
<EventRefList><EventRef Name=":accepting"/><EventRef Name="a"/><EventRef Name="s[2]"/></EventRefList>
<StateList><State Initial="true" Name="e0"/></StateList>
<TransitionList><Transition Source="e0" Event="a" Target="e0"/></TransitionList>
</Automaton>
<Automaton Kind="SPEC" Name="F">
<EventRefList><EventRef Name="a"/></EventRefList>
<StateList><State Initial="true" Name="f0"/><State Name="f1"/></StateList>
<TransitionList><Transition Source="f0" Event="a" Target="f1"/></TransitionList>
</Automaton>
</AutomataList>
</ProductDES>
'''


@pytest.mark.parametrize('kind', ['wmod', 'wdes'])
def test_waters_semantics(tmp_path, kind):
    if kind == 'wmod':
        path = module(tmp_path, FEATURES)
    else:
        path = tmp_path / 'test.wdes'
        path.write_text(FEATURES_DES)
    with pytest.warns(SupremicaWarning, match=r"forbidden states \['q2'\] of 'P'"):
        (P,), (E, F), SUP_list = supremica_to_deslab(str(path))
    assert SUP_list == []
    # an alias is a transition for each of its events, and so is an edge with several events
    assert transitions(P) == {('q0', 'a', 'q1'), ('q0', 'b', 'q1'), ('q1', 's[1]', 'q0'),
                              ('q1', 's[2]', 'q0'), ('q1', 'b', 'q2')}
    assert P.X0 == {'q0'} and P.Xm == {'q0'} and P.X == {'q0', 'q1', 'q2'}
    assert P.Sigcon == {'a', 's[1]', 's[2]'} and P.Sigobs == {'a', 's[1]', 's[2]'}
    # blocked events belong to the alphabet; :accepting as blocked event: no marked state
    assert E.Sigma == {'a', 's[2]'} and E.Xm == frozenset()
    # without :accepting all the states are marked
    assert F.Xm == {'f0', 'f1'} and F.Sigcon == {'a'}


def test_forbidden_states_removed(tmp_path):
    (P,), _, _ = supremica_to_deslab(module(tmp_path, FEATURES), forbidden='remove')
    assert P.X == {'q0', 'q1'} and ('q1', 'b', 'q2') not in transitions(P)
    assert P.Sigma == {'a', 'b', 's[1]', 's[2]'}
    body = EVENTS + '''<ComponentList><SimpleComponent Kind="SPEC" Name="E"><Graph><NodeList>
<SimpleNode Initial="true" Name="e0"><EventList><SimpleIdentifier Name=":forbidden"/></EventList></SimpleNode>
</NodeList></Graph></SimpleComponent></ComponentList>
'''
    with pytest.warns(SupremicaWarning, match='initial state of .E. is forbidden'):
        _, (E,), _ = supremica_to_deslab(module(tmp_path, body), forbidden='remove')
    assert E.empty and E.name == 'E'
    with pytest.raises(invalidArgument):
        supremica_to_deslab(module(tmp_path, body), forbidden='delete')


def test_properties_are_left_out(tmp_path):
    body = EVENTS + '''<ComponentList><SimpleComponent Kind="PROPERTY" Name="never_b"><Graph><NodeList>
<SimpleNode Initial="true" Name="p0"/></NodeList></Graph></SimpleComponent></ComponentList>
'''
    with pytest.warns(SupremicaWarning, match="'never_b' of kind PROPERTY is left out"):
        assert supremica_to_deslab(module(tmp_path, body)) == ([], [], [])


@pytest.mark.parametrize('body', [
    # extended finite automata
    '<ComponentList><VariableComponent Name="v"/></ComponentList>',
    '''<ComponentList><SimpleComponent Kind="PLANT" Name="P"><Graph><NodeList>
<SimpleNode Initial="true" Name="q0"/></NodeList><EdgeList><Edge Source="q0" Target="q0">
<LabelBlock><SimpleIdentifier Name="a"/></LabelBlock><GuardActionBlock/></Edge></EdgeList>
</Graph></SimpleComponent></ComponentList>''',
    # event that is not declared
    '''<ComponentList><SimpleComponent Kind="PLANT" Name="P"><Graph><NodeList>
<SimpleNode Initial="true" Name="q0"/></NodeList><EdgeList><Edge Source="q0" Target="q0">
<LabelBlock><SimpleIdentifier Name="c"/></LabelBlock></Edge></EdgeList>
</Graph></SimpleComponent></ComponentList>''',
    # edge to a state that does not exist
    '''<ComponentList><SimpleComponent Kind="PLANT" Name="P"><Graph><NodeList>
<SimpleNode Initial="true" Name="q0"/></NodeList><EdgeList><Edge Source="q0" Target="q9">
<LabelBlock><SimpleIdentifier Name="a"/></LabelBlock></Edge></EdgeList>
</Graph></SimpleComponent></ComponentList>''',
])
def test_unsupported_or_invalid_modules(tmp_path, body):
    with pytest.raises(invalidArgument):
        supremica_to_deslab(module(tmp_path, EVENTS + body + '\n'))


def test_drawings_show_the_names_of_supremica():
    from deslab.graphics.drawing import automaton2svg
    G_list, SPEC_list, _ = convert(os.path.join(DATA, 'bote_hombre_cabra_lobo_repollo_2025-2.wmod'))
    hombre, lobo = G_list[1:3]
    assert hombre.symDict == {e: e.replace('_', r'\_') for e in hombre.Sigma}
    for A in (hombre, hombre // lobo):
        svg = automaton2svg(A)
        assert all('>%s<' % e in svg for e in A.Sigma)


def test_example_of_the_help(monkeypatch):
    monkeypatch.chdir(DATA)
    finder = doctest.DocTestFinder()
    runner = doctest.DocTestRunner()
    with pytest.warns(SupremicaWarning, match='forbidden states'):
        for test in finder.find(supremica_to_deslab, globs=dict(vars(deslab))):
            runner.run(test)
    assert runner.summarize(verbose=False) == (0, 6)


def test_notebook(monkeypatch, capsys, tmp_path):
    """runs the cells of notebooks/DESlab_supremica.ipynb, without the
    installation cell and the drawings; the modules it writes go to tmp_path"""
    notebooks = os.path.join(os.path.dirname(__file__), '..', 'notebooks')
    path = os.path.join(notebooks, 'DESlab_supremica.ipynb')
    with open(path, encoding='utf-8') as f:
        cells = [''.join(c['source']) for c in json.load(f)['cells'] if c['cell_type'] == 'code']
    monkeypatch.chdir(notebooks)
    namespace = {}
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', SupremicaWarning)
        for source in cells[1:]:  # cells[0] installs DESlab in Colab
            exec(compile(source, path, 'exec'), namespace)
            namespace['draw'] = lambda *automata, **options: None
            namespace['help'] = lambda *objects: None
            if 'CARPETA' in namespace and not os.path.isabs(namespace['CARPETA']):
                assert namespace['CARPETA'] == os.path.join('..', 'tests', 'data', 'supremica')
                namespace['CARPETA'] = os.path.abspath(namespace['CARPETA'])
                monkeypatch.chdir(tmp_path)
    output = capsys.readouterr().out
    assert output.count('isomorfos: True') == 2
    assert 'P sin los estados prohibidos es igual a SUP: True' in output
    assert '19 eventos, 7 cruces:' in output
    assert 'el supervisor leído es isomorfo a S: True' in output
    assert sorted(os.listdir(tmp_path / 'Supremica_Generated')) == ['dos_maquinas.wmod',
                                                                    'sin_sigcon.wmod']
    # the specification without Sigcon is written with b1 uncontrollable, as in M1
    _, (E,), _ = supremica_to_deslab(str(tmp_path / 'Supremica_Generated' / 'sin_sigcon.wmod'))
    assert E.Sigcon == {'a2'}


def test_not_a_supremica_file(tmp_path):
    path = tmp_path / 'other.xml'
    path.write_text('<?xml version="1.0"?><Other/>')
    with pytest.raises(invalidArgument):
        supremica_to_deslab(str(path))


# ---------------------------------------------------------------------------
# deslab_to_supremica
#
# data/supremica/from_deslab has, for the modules that deslab_to_supremica
# writes for the models below, the automata compiled by Supremica
# (<name>.wdes) and the supervisor of wcheck -mono -synth (<name>_sup.wdes).
# ---------------------------------------------------------------------------

FROM_DESLAB = os.path.join(DATA, 'from_deslab')


def buffer_models():
    """two machines and a buffer of capacity 1 (notebook DESlab_Colab_supervisorio)"""
    I1, W1, I2, W2, a1, b1, a2, b2, B0, B1 = 'I1 W1 I2 W2 a1 b1 a2 b2 B0 B1'.split()
    table = [(a1, '\\alpha_1'), (b1, '\\beta_1'), (a2, '\\alpha_2'), (b2, '\\beta_2')]
    M1 = fsa([I1, W1], [a1, b1], [(I1, a1, W1), (W1, b1, I1)], [I1], [I1], table, Sigcon=[a1],
             name='$M_1$')
    M2 = fsa([I2, W2], [a2, b2], [(I2, a2, W2), (W2, b2, I2)], [I2], [I2], table, Sigcon=[a2],
             name='$M_2$')
    E = fsa([B0, B1], [b1, a2], [(B0, b1, B1), (B1, a2, B0)], [B0], [B0], table, Sigcon=[a2],
            name='$E$ -- buffer', type='specification')
    G = M1 // M2
    return [M1, M2], [E], [supcontrollable(G // E, G).setpar(type='supervisor')]


def factory_models():
    """examples/example_supervisorio.py: Sigcon is given only to the composed plant"""
    x0, x1, y0, y1, z0, z1, z2, z3 = 'x0 x1 y0 y1 z0 z1 z2 z3'.split()
    h10, h11, h20, h21 = 'xh10 xh11 xh20 xh21'.split()
    e1, e2, e3, e4, e5, e60, e80, e62, e82 = 'e1 e2 e3 e4 e5 e60 e80 e62 e82'.split()
    G1 = fsa([x0, x1], [e1, e2], [(x0, e1, x1), (x1, e2, x0)], [x0], [x0], name='$G_{M1}$')
    G2 = fsa([y0, y1], [e3, e4], [(y0, e3, y1), (y1, e4, y0)], [y0], [y0], name='$G_{M2}$')
    G3 = fsa([z0, z1, z2, z3], [e5, e62, e82, e80, e60],
             [(z0, e5, z1), (z1, e60, z2), (z2, e62, z0), (z1, e80, z3), (z3, e82, z0)],
             [z0], [z0], name='$G_{ut}$')
    G = (G1 // G2 // G3).setpar(Sigcon={e1, e3, e5}, name='G')
    H1 = fsa([h10, h11], [e2, e82, e3], [(h10, e2, h11), (h10, e82, h11), (h11, e3, h10)],
             [h10], [h10, h11], name='$H_{spec,1}$', type='specification')
    H2 = fsa([h20, h21], [e4, e5], [(h20, e4, h21), (h21, e5, h20)], [h20], [h20, h21],
             name='$H_{spec,2}$', type='specification')
    return [G], [H1, H2], [supcontrollable(G // H1 // H2, G).setpar(type='supervisor')]


def special_models():
    """an observer (states that are sets), numeric events, two initial states,
    no marked states and the empty automaton"""
    x0, x1, x2, a, b, u = 'x0 x1 x2 a b u'.split()
    G = fsa([x0, x1, x2], [a, b, u], [(x0, u, x1), (x1, a, x2), (x0, a, x0), (x2, b, x0)],
            [x0], [x2], Sigobs=[a, b], Sigcon=[a], name='G')
    N = fsa([x0, x1], ['1', '2'], [(x0, '1', x1), (x1, '2', x0), (x0, '1', x0)], [x0, x1], [],
            Sigcon=['1'], name='N')
    return [G], [observer(G).setpar(name='Obs'), N], [fsa()]


MODELS = {'buffer': buffer_models, 'factory': factory_models, 'special': special_models}


def same_automata(A, B):
    if A.empty or B.empty:
        return A.empty and B.empty and A.name == B.name
    return (are_automataequal(A, B) and (A.Sigcon, A.Sigobs, A.type, A.name) ==
            (B.Sigcon, B.Sigobs, B.type, B.name))


@pytest.mark.parametrize('name', MODULES)
def test_course_modules_are_written_back(tmp_path, name):
    lists = convert(os.path.join(DATA, name + '.wmod'))
    path = str(tmp_path / 'module.wmod')
    with warnings.catch_warnings():
        warnings.simplefilter('error', SupremicaWarning)
        assert deslab_to_supremica(*lists, path) == path
    back = supremica_to_deslab(path)
    for written, read in zip(lists, back):
        assert len(written) == len(read)
        assert all(same_automata(A, B) for A, B in zip(written, read))


@pytest.mark.parametrize('name', sorted(MODELS))
def test_written_modules_are_compiled_by_supremica_as_in_deslab(tmp_path, name):
    G_list, SPEC_list, SUP_list = MODELS[name]()
    path = str(tmp_path / (name + '.wmod'))
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', SupremicaWarning)
        deslab_to_supremica(G_list, SPEC_list, SUP_list, path)
    written = sum(supremica_to_deslab(path), [])
    compiled = sum(convert(os.path.join(FROM_DESLAB, name + '.wdes')), [])
    assert [A.name for A in written] == [A.name for A in compiled]
    assert all(same_automata(A, B) for A, B in zip(written, compiled))


@pytest.mark.parametrize('name', ['buffer', 'factory'])
def test_supremica_synthesises_the_supervisor_of_deslab(name):
    G_list, SPEC_list, (K,) = MODELS[name]()
    _, _, (SUP,) = convert(os.path.join(FROM_DESLAB, name + '_sup.wdes'))
    assert are_isomorphic(K, SUP)


def test_names_and_kinds_of_events(tmp_path):
    path = str(tmp_path / 'factory.wmod')
    with pytest.warns(SupremicaWarning, match=r"controllability of the events \['e2', 'e4', 'e82'\]"):
        deslab_to_supremica(*factory_models(), path)
    (G,), (H1, H2), (K,) = supremica_to_deslab(path)
    # the classification of the plant: H1 and H2 have all their events controllable
    assert H1.Sigcon == {'e3'} and H2.Sigcon == {'e5'}
    assert (H1.name, H2.name, K.name) == ('H_{spec,1}', 'H_{spec,2}', 'K^{↑C}')
    # the states of a composition are named as in Supremica
    assert ('x0', 'y0', 'z0') in factory_models()[0][0].X and 'x0.y0.z0' in G.X
    path = str(tmp_path / 'special')
    with pytest.warns(SupremicaWarning, match=r"cannot edit the names of the events \['1', '2'\]"):
        assert deslab_to_supremica(*special_models(), path) == path + '.wmod'
    (G,), (O, N), (empty,) = supremica_to_deslab(path + '.wmod')
    assert O.X == {'{x0,x1}', '{x0,x1,x2}'} and G.Sigobs == {'a', 'b'}
    assert N.X0 == {'x0', 'x1'} and N.Xm == frozenset() and not N.is_dfa()
    assert empty.empty and empty.name == 'SUP1'
    text = open(path + '.wmod', encoding='utf-8').read()
    assert '<Graph Deterministic="false"/>' in text and 'Observable="false" Name="u"' in text


def test_untitled_and_repeated_names(tmp_path):
    A = fsa(['q'], ['a'], [('q', 'a', 'q')], ['q'], ['q'], Sigcon=['a'])
    B = A.setpar(name='A')
    path = str(tmp_path / 'names.wmod')
    deslab_to_supremica([A, A, B], [A, B], B, path, comment='Two <names>')
    G_list, SPEC_list, SUP_list = supremica_to_deslab(path)
    assert [X.name for X in G_list + SPEC_list + SUP_list] == ['G1', 'G2', 'A', 'E1', 'A_2', 'A_3']
    assert '<B:Comment>Two &lt;names&gt;</B:Comment>' in open(path, encoding='utf-8').read()


def test_layout(tmp_path):
    lists = buffer_models()
    with_layout, without = str(tmp_path / 'with.wmod'), str(tmp_path / 'without.wmod')
    deslab_to_supremica(*lists, with_layout)
    deslab_to_supremica(*lists, without, layout=False)
    text = open(with_layout, encoding='utf-8').read()
    states = sum(len(A) for L in lists for A in L)
    edges = sum(len({(x, y) for x, y, _ in A.Graph.edges(keys=True)}) for L in lists for A in L)
    assert text.count('<PointGeometry>') == states and text.count('<SplineGeometry>') == edges
    assert text.count('<LabelGeometry') == states + edges
    assert 'Geometry' not in open(without, encoding='utf-8').read()
    assert all(same_automata(A, B) for A, B in zip(sum(supremica_to_deslab(with_layout), []),
                                                   sum(supremica_to_deslab(without), [])))


def test_automata_that_supremica_cannot_have(tmp_path):
    path = str(tmp_path / 'bad.wmod')
    A = fsa(['q0', 'q1'], ['a', epsilon], [('q0', epsilon, 'q1')], ['q0'], ['q1'])
    with pytest.raises(invalidArgument, match='epsilon'):
        deslab_to_supremica([A], [], [], path)
    A = fsa([1, '1'], ['a'], [(1, 'a', '1')], [1], [1])
    with pytest.raises(invalidArgument, match='same name'):
        deslab_to_supremica([A], [], [], path)
    A = fsa(['q'], [':accepting'], [], ['q'], ['q'])
    with pytest.raises(invalidArgument, match='marking proposition'):
        deslab_to_supremica([A], [], [], path)
    with pytest.raises(invalidArgument, match='DESlab automata'):
        deslab_to_supremica(['G1'], [], [], path)
    assert not os.path.exists(path)


def test_example_of_the_help_of_deslab_to_supremica(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    runner = doctest.DocTestRunner()
    for test in doctest.DocTestFinder().find(deslab_to_supremica, globs=dict(vars(deslab))):
        runner.run(test)
    assert runner.summarize(verbose=False) == (0, 6)
