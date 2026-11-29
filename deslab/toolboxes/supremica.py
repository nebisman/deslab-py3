"""Supremica toolbox: conversion between Supremica (Waters) files and DESlab automata.

:func:`supremica_to_deslab` reads the modules (.wmod) of the Supremica IDE
and the product DES files (.wdes) of the Waters command line tools, and
gives their plants, specifications and supervisors as fsa automata.
:func:`deslab_to_supremica` writes lists of plants, specifications and
supervisors as a Supremica module (.wmod). Warnings about the parts of a
model that change in a conversion are :class:`SupremicaWarning`.
"""
#    DESLab v2 Copyright (C) 2026 by
#    Leonardo Bermeo <lbermeoc@unal.edu.co>
#    Mateo Rodríguez <atarodriguezper@unal.edu.co>
#    Edgar Sepulveda <ehsepulvedao@unal.edu.co>
#    MIT license (see LICENSE).

import json
import os
import re
import sys
import warnings
import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr

from ..src.automatadefs import fsa
from ..src.def_const import epsilon
from ..src.exceptions import invalidArgument
from ..src.utilities import _sortkey

__all__ = ['supremica_to_deslab', 'deslab_to_supremica', 'SupremicaWarning']

ACCEPTING = ':accepting'
FORBIDDEN = ':forbidden'
PROPOSITION = 'PROPOSITION'
CONTROLLABLE = 'CONTROLLABLE'
# kind of the Supremica component -> (index of the returned list, DESlab type)
KINDS = {'PLANT': (0, 'plant'), 'SPEC': (1, 'specification'),
         'SUPERVISOR': (2, 'supervisor')}
# DESlab draws the names of states and events as LaTeX: these characters are
# escaped in the labels so that the drawings show the names of Supremica
LATEX_ESCAPES = str.maketrans({c: '\\' + c for c in '_^{}$~ '})
# elements of a module that need the evaluation of the Waters compiler
UNSUPPORTED = {'VariableComponent': 'variables of extended finite automata',
               'ForeachComponent': 'foreach blocks',
               'ForeachEvent': 'foreach blocks',
               'Instance': 'module instances',
               'GuardActionBlock': 'guards and actions of extended finite automata',
               'GroupNode': 'group nodes'}


class SupremicaWarning(UserWarning):
    """Warning for the parts of a Supremica file that the conversion
    changes or leaves out."""


def supremica_to_deslab(filename, marking=ACCEPTING, forbidden='keep'):
    """Convert the automata of a Supremica file into DESlab automata.

        G_list, SPEC_list, SUP_list = supremica_to_deslab(filename)

    Parameters
    ----------
    filename : str or pathlib.Path
        A Supremica module (.wmod), the file that the Supremica IDE saves,
        or a product DES (.wdes), the file that the Waters command line
        tools save, for instance the supervisor of ``wcheck -synth -o``.
        The kind of file is taken from its content, not its extension.
    marking : str, optional
        Proposition of the marked states (default ``':accepting'``).
    forbidden : {'keep', 'remove'}, optional
        What to do with the states that have the proposition
        ``':forbidden'``. DESlab has no forbidden states: with ``'keep'``
        (default) they are ordinary states, and a warning lists them; with
        ``'remove'`` they are deleted with their transitions.

    Returns
    -------
    G_list : list of fsa
        The components of kind PLANT, with type ``'plant'``.
    SPEC_list : list of fsa
        The components of kind SPEC, with type ``'specification'``.
    SUP_list : list of fsa
        The components of kind SUPERVISOR, with type ``'supervisor'``.

    Each list keeps the order of the components in the file. The
    automata, their states and their events keep their names, as
    strings. The drawings show these names as Supremica does: the table
    of LaTeX labels of each automaton escapes the characters that DESlab
    draws as LaTeX (``_ ^ { } $ ~`` and spaces), so that ``bi_ha`` is
    not drawn with a subscript.

    Raises
    ------
    invalidArgument
        If the file is not a Supremica module or product DES, if it uses
        an event that is not declared or an edge to a state that does not
        exist, or if it has parts that need the compiler of Supremica:
        extended finite automata (variables, guards and actions), foreach
        blocks, group nodes, module instances or constant aliases.

    Warns
    -----
    SupremicaWarning
        For each part of the file that the conversion leaves out or
        changes: components of kind PROPERTY, which are left out; edges
        without events, which are left out; components without initial
        state, which give the empty automaton (with the name of the
        component); forbidden states; propositions other than ``marking``
        and ``':forbidden'``. Supremica refuses to compile the files with
        edges without events or components without initial state.

    Notes
    -----
    The conversion gives each automaton as the compiler of Supremica
    does:

    - the initial states are the nodes with ``Initial="true"``;
    - the events of an automaton are the events of its edges and its
      blocked events (the events of the label block of the graph, which
      the automaton never enables); an edge with several events, or with
      an event alias, gives a transition for each event. An event of an
      array is named as in Supremica, for instance ``s[1]``;
    - ``Sigcon`` has the events declared ``CONTROLLABLE`` and ``Sigobs``
      the events not declared ``Observable="false"``;
    - the marked states are the states with the proposition ``marking``.
      An automaton in which no state has it, and that does not have it as
      blocked event, has all its states marked.

    In the synthesis, Supremica removes the forbidden states of the
    specifications, the same as ``forbidden='remove'``. The forbidden
    states of a plant ``G`` cannot be removed from the plant, which then
    would not generate the strings that reach them; they are avoided
    with a specification, the automaton that ``forbidden='remove'`` gives
    for ``G``.

    In Supremica an event of a specification that no plant has is
    always possible in the plant, while ``supcontrollable(H, G)`` only
    uses the events of ``G``. Then the supervisors are the same when
    the events of the specifications are events of the plants.

    Examples
    --------
    >>> G_list, SPEC_list, SUP_list = supremica_to_deslab('Maquina_simple_2025.wmod')
    >>> M1, M2 = G_list[:2]
    >>> E12, = SPEC_list
    >>> SUP, = SUP_list
    >>> K = supcontrollable(M1 // M2 // E12, M1 // M2)
    >>> are_isomorphic(K, SUP)
    True
    """
    if forbidden not in ('keep', 'remove'):
        raise invalidArgument("forbidden must be 'keep' or 'remove'")
    root = ET.parse(filename).getroot()
    if _local(root.tag) == 'Module':
        events, automata = _read_module(root)
    elif _local(root.tag) == 'ProductDES':
        events, automata = _read_des(root)
    else:
        raise invalidArgument('%s is not a Supremica module (.wmod) or product DES (.wdes)'
                              % filename)
    lists = ([], [], [])
    for aut in automata:
        if aut['kind'] not in KINDS:
            _warn("component '%s' of kind %s is left out" % (aut['name'], aut['kind']))
            continue
        index, autotype = KINDS[aut['kind']]
        lists[index].append(_to_fsa(aut, events, autotype, marking, forbidden))
    return lists


def _warn(message):
    """warning attributed to the first caller outside this module"""
    frame, level = sys._getframe(0), 1
    while frame.f_back is not None and frame.f_globals.get('__name__') == __name__:
        frame, level = frame.f_back, level + 1
    warnings.warn(message, SupremicaWarning, stacklevel=level)


def _local(tag):
    """name of an XML element without its namespace"""
    return tag.rsplit('}', 1)[-1]


def _children(elem, name):
    return [child for child in elem if _local(child.tag) == name]


def _child(elem, name):
    found = _children(elem, name)
    return found[0] if found else None


def _check_supported(root):
    for elem in root.iter():
        tag = _local(elem.tag)
        if tag in UNSUPPORTED:
            raise invalidArgument('the conversion does not support %s (element %s)'
                                  % (UNSUPPORTED[tag], tag))
    aliases = _child(root, 'ConstantAliasList')
    if aliases is not None and len(aliases):
        raise invalidArgument('the conversion does not support constant aliases')


def _identifier(elem):
    """name of a SimpleIdentifier, or of an IndexedIdentifier with
    constant indices as Supremica names it, for instance s[1]"""
    tag = _local(elem.tag)
    name = elem.get('Name')
    if tag == 'SimpleIdentifier':
        return name
    if tag == 'IndexedIdentifier':
        indices = []
        for index in elem:
            if _local(index.tag) == 'IntConstant':
                indices.append(index.get('Value'))
            elif _local(index.tag) == 'SimpleIdentifier':
                indices.append(index.get('Name'))
            else:
                raise invalidArgument('the conversion does not support the index %s of %s'
                                      % (_local(index.tag), name))
        return name + ''.join('[%s]' % i for i in indices)
    raise invalidArgument('the conversion does not support the identifier %s' % tag)


def _read_module(root):
    """events and automata of a Waters module (.wmod)"""
    _check_supported(root)
    events = {}  # name -> (kind, observable)
    decls = _child(root, 'EventDeclList')
    for decl in (decls if decls is not None else []):
        events[decl.get('Name')] = (decl.get('Kind'), decl.get('Observable', 'true') != 'false')
    alias_list = _child(root, 'EventAliasList')
    aliases = {}
    for alias in (alias_list if alias_list is not None else []):
        expr = _child(alias, 'EventListExpression')
        items = _child(expr, 'EventList') if expr is not None else None
        aliases[alias.get('Name')] = list(items) if items is not None else []

    def labels(block, where, expanding=()):
        """names of the events of a label block, with the aliases expanded"""
        names = []
        for item in (block if block is not None else []):
            if _local(item.tag) == 'LabelGeometry':
                continue
            name = _identifier(item)
            if name in aliases:
                if name in expanding:
                    raise invalidArgument('event alias %s is defined in terms of itself' % name)
                names += labels(aliases[name], where, expanding + (name,))
            elif name in events or name.split('[', 1)[0] in events:
                names.append(name)
            else:
                raise invalidArgument('event %s of %s is not declared' % (name, where))
        return names

    automata = []
    components = _child(root, 'ComponentList')
    for comp in (components if components is not None else []):
        name = comp.get('Name')
        graph = _child(comp, 'Graph')
        # a nondeterministic graph may have no initial state (the empty automaton)
        deterministic = graph is None or graph.get('Deterministic', 'true') != 'false'
        aut = {'name': name, 'kind': comp.get('Kind'), 'states': [], 'initial': [],
               'props': {}, 'alphabet': set(), 'transitions': [],
               'deterministic': deterministic}
        automata.append(aut)
        if graph is None:
            continue
        blocked = labels(_child(graph, 'LabelBlock'), name)
        aut['alphabet'].update(blocked)
        nodes = _child(graph, 'NodeList')
        for node in (nodes if nodes is not None else []):
            state = node.get('Name')
            aut['states'].append(state)
            if node.get('Initial', 'false') == 'true':
                aut['initial'].append(state)
            aut['props'][state] = set(labels(_child(node, 'EventList'), name))
        edges = _child(graph, 'EdgeList')
        for edge in (edges if edges is not None else []):
            source, target = edge.get('Source'), edge.get('Target')
            for state in (source, target):
                if state not in aut['props']:
                    raise invalidArgument('edge of %s uses the state %s, which is not a node'
                                          % (name, state))
            edge_events = labels(_child(edge, 'LabelBlock'), name)
            if not edge_events:
                _warn("edge from %s to %s of '%s' has no events and is left out"
                      % (source, target, name))
            for event in edge_events:
                aut['transitions'].append((source, event, target))
                aut['alphabet'].add(event)
    for aut in automata:
        _split_propositions(aut, events)
    return events, automata


def _kind(events, name):
    """kind and observability of an event (the events of an array
    are declared with the name of the array)"""
    return events.get(name) or events.get(name.split('[', 1)[0])


def _split_propositions(aut, events):
    """separates the propositions of the alphabet of an automaton of a module:
    a proposition belongs to the alphabet if a state has it or it is a blocked event"""
    props = {e for e in aut['alphabet'] if _kind(events, e)[0] == PROPOSITION}
    for state, state_props in aut['props'].items():
        for p in state_props:
            if _kind(events, p)[0] != PROPOSITION:
                raise invalidArgument('the state %s of %s has the event %s, which is not a proposition'
                                      % (state, aut['name'], p))
        props |= state_props
    for (x, e, y) in aut['transitions']:
        if _kind(events, e)[0] == PROPOSITION:
            raise invalidArgument('the transition (%s, %s, %s) of %s uses a proposition'
                                  % (x, e, y, aut['name']))
    aut['alphabet'] -= props
    aut['propositions'] = props


def _read_des(root):
    """events and automata of a Waters product DES (.wdes)"""
    events = {}
    event_list = _child(root, 'EventList')
    for event in (event_list if event_list is not None else []):
        events[event.get('Name')] = (event.get('Kind'), event.get('Observable', 'true') != 'false')
    automata = []
    automata_list = _child(root, 'AutomataList')
    for elem in (automata_list if automata_list is not None else []):
        refs = _child(elem, 'EventRefList')
        alphabet = {ref.get('Name') for ref in (refs if refs is not None else [])}
        props = {e for e in alphabet if events[e][0] == PROPOSITION}
        aut = {'name': elem.get('Name'), 'kind': elem.get('Kind'), 'states': [], 'initial': [],
               'props': {}, 'alphabet': alphabet - props, 'propositions': props,
               'transitions': [], 'deterministic': False}
        states = _child(elem, 'StateList')
        for state in (states if states is not None else []):
            name = state.get('Name')
            aut['states'].append(name)
            if state.get('Initial', 'false') == 'true':
                aut['initial'].append(name)
            refs = _child(state, 'EventRefList')
            aut['props'][name] = {ref.get('Name') for ref in (refs if refs is not None else [])}
        transitions = _child(elem, 'TransitionList')
        for trans in (transitions if transitions is not None else []):
            aut['transitions'].append((trans.get('Source'), trans.get('Event'), trans.get('Target')))
        automata.append(aut)
    return events, automata


def _to_fsa(aut, events, autotype, marking, forbidden):
    """DESlab automaton of a component read from the file"""
    name, states, props = aut['name'], aut['states'], aut['props']
    if marking in aut['propositions']:
        marked = [x for x in states if marking in props[x]]
    else:
        marked = list(states)  # Supremica: all the states are marked
    others = aut['propositions'] - {marking, FORBIDDEN}
    if others:
        _warn("propositions %s of '%s' are left out" % (sorted(others), name))
    bad = [x for x in states if FORBIDDEN in props[x]]
    transitions = aut['transitions']
    if bad and forbidden == 'remove':
        states = [x for x in states if x not in bad]
        transitions = [(x, e, y) for (x, e, y) in transitions if x in states and y in states]
        marked = [x for x in marked if x in states]
    elif bad:
        _warn("forbidden states %s of '%s' are kept as ordinary states" % (bad, name))
    initial = [x for x in aut['initial'] if x in states]
    if not initial:
        if not aut['initial'] and aut['deterministic']:
            _warn("'%s' has no initial state, it is converted to the empty automaton" % name)
        elif aut['initial']:
            _warn("the initial state of '%s' is forbidden, it is converted to the empty automaton"
                  % name)
        return fsa().setpar(name=name)
    Sigma = aut['alphabet']
    Sigcon = frozenset(e for e in Sigma if _kind(events, e)[0] == CONTROLLABLE)
    Sigobs = frozenset(e for e in Sigma if _kind(events, e)[1])
    table = [(x, x.translate(LATEX_ESCAPES)) for x in list(states) + sorted(Sigma)
             if x.translate(LATEX_ESCAPES) != x]
    return fsa(states, Sigma, transitions, initial, marked, table, Sigobs=Sigobs, Sigcon=Sigcon,
               name=name, type=autotype)


# ---------------------------------------------------------------------------
# DESlab -> Supremica
# ---------------------------------------------------------------------------

# names of the automata that DESlab gives by default
DEFAULT_NAMES = ('', 'untitled', 'Empty Automaton')
# names of events that the editor of Supremica can parse
IDENTIFIER = re.compile(r'[A-Za-z_][A-Za-z0-9_:]*\Z')
# layout in the Supremica editor (pixels): margin, offset of the names of the
# states and approximate size of the characters of the labels of the edges
MARGIN = 48
SCALE = 1.8  # pixels of the Supremica editor per point of graphviz
MIN_SEP = 0.5  # minimum nodesep and ranksep of the layout, in inches
NODE_LABEL = (5, 5)
CHAR_WIDTH = 7
LINE_HEIGHT = 14


def deslab_to_supremica(G_list, SPEC_list, SUP_list, filename, layout=True, comment=None):
    """Write DESlab automata as a Supremica module (.wmod).

        deslab_to_supremica(G_list, SPEC_list, SUP_list, filename)

    Parameters
    ----------
    G_list : list of fsa
        Plants, written as components of kind PLANT.
    SPEC_list : list of fsa
        Specifications, written as components of kind SPEC.
    SUP_list : list of fsa
        Supervisors, written as components of kind SUPERVISOR.
        An empty list, or None, writes no component of that kind, and a
        single automaton can be given instead of a list.
    filename : str or pathlib.Path
        The module to write. The extension .wmod is added when the name
        has none. The name of the module is the name of the file.
    layout : bool, optional
        Write the positions of the states, the edges and their labels,
        computed with graphviz as the drawings of DESlab (default True).
        Without them, or when the program dot of graphviz is not
        installed, the Supremica editor places the states by itself.
    comment : str, optional
        Comment of the module, shown by the Supremica editor.

    Returns
    -------
    str
        The name of the file written.

    Raises
    ------
    invalidArgument
        If an automaton has epsilon transitions, which Supremica does not
        have, if two states of an automaton or two events get the same
        name in Supremica (for instance the state 1 and the state '1'),
        or if an event is named ':accepting'.

    Warns
    -----
    SupremicaWarning
        If the automata do not agree on the controllability or the
        observability of an event, and if the names of some events are
        not identifiers that the Supremica editor can parse (a letter or
        _ followed by letters, digits, _ or :). Supremica compiles and
        synthesises these events, but its editor cannot edit their names.

    Notes
    -----
    The module has the components in the order of the lists, and
    ``supremica_to_deslab`` reads it back as the same automata, with
    their names converted to strings:

    - components are named by the ``name`` of each automaton, as text
      when it is a LaTeX label (``'$G_1$'`` gives ``'G₁'``). Automata
      without name (``'untitled'``) are named G1, G2, ... in G_list,
      E1, E2, ... in SPEC_list and SUP1, SUP2, ... in SUP_list; a
      repeated name gets the suffix _2, _3, ...;
    - states and events keep their names. The name of a state that is
      not a string is its text, and the states of a composition, which
      are tuples, are named as Supremica names them, with the names of
      their components joined by dots: ``('B0', 'D1')`` gives ``'B0.D1'``.
      A set of states, as the states of an observer, gives ``'{x1,x2}'``;
    - the events of an automaton without transitions are written as
      blocked events of its graph, so that they stay in its alphabet;
    - the marked states have the proposition ':accepting'. An automaton
      without marked states has ':accepting' as blocked event, since
      Supremica marks all the states of an automaton in which no state
      has ':accepting';
    - Supremica declares the controllability and the observability of
      each event once for all the automata. An event is controllable
      (observable) if it is so in some plant that has it, which is the
      classification of the composition of the plants that
      ``supcontrollable(H, G)`` uses; an event that no plant has is
      controllable (observable) if it is so in some automaton;
    - automata with several initial states or nondeterministic
      transitions are written with ``Deterministic="false"``, and the
      empty automaton as a nondeterministic graph without states, which
      Supremica takes as the empty language.

    Examples
    --------
    >>> D, O, s, e = syms('D O s e')
    >>> M = fsa([D, O], [s, e], [(D, s, O), (O, e, D)], [D], [D], Sigcon=[s], name='M')
    >>> E = fsa([D], [s, e], [(D, s, D)], [D], [D], Sigcon=[s], name='E')
    >>> deslab_to_supremica([M], [E], [], 'machine.wmod')
    'machine.wmod'
    >>> G_list, SPEC_list, SUP_list = supremica_to_deslab('machine.wmod')
    >>> are_automataequal(G_list[0], M) and are_automataequal(SPEC_list[0], E)
    True
    """
    groups = [_as_list(G_list), _as_list(SPEC_list), _as_list(SUP_list)]
    path = os.fspath(filename)
    if os.path.splitext(path)[1] == '':
        path += '.wmod'
    module = os.path.splitext(os.path.basename(path))[0]
    events = _declared_events(groups)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<Module xmlns="http://waters.sourceforge.net/xsd/module" '
             'xmlns:B="http://waters.sourceforge.net/xsd/base" Name=%s>' % quoteattr(module)]
    if comment:
        lines.append('<B:Comment>%s</B:Comment>' % _escape(comment))
    lines.append('<EventDeclList>')
    lines.append('<EventDecl Kind="PROPOSITION" Name=":accepting"/>')
    for name, (controllable, observable) in events.items():
        lines.append('<EventDecl Kind="%s"%s Name=%s/>'
                     % ('CONTROLLABLE' if controllable else 'UNCONTROLLABLE',
                        '' if observable else ' Observable="false"', quoteattr(name)))
    lines += ['</EventDeclList>', '<ComponentList>']
    names = _component_names(groups)
    use_layout = layout
    for kind, group, group_names in zip(('PLANT', 'SPEC', 'SUPERVISOR'), groups, names):
        for A, name in zip(group, group_names):
            positions = None
            if use_layout and not A.empty:
                try:
                    positions = _layout(A)
                except _NoLayout as error:
                    _warn('the module is written without layout: %s' % error)
                    use_layout = False
            lines += _component(A, kind, name, positions)
    lines += ['</ComponentList>', '</Module>']
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return path


def _as_list(automata):
    """list of automata given as a list, a single automaton or None"""
    if automata is None:
        return []
    if isinstance(automata, fsa):
        return [automata]
    automata = list(automata)
    for A in automata:
        if not isinstance(A, fsa):
            raise invalidArgument('the lists must contain DESlab automata (fsa), not %r' % (A,))
    return automata


def _escape(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def _name(x):
    """name in Supremica of a state or an event"""
    if isinstance(x, str):
        return x
    if isinstance(x, tuple):
        return '.'.join(_name(i) for i in x)
    if isinstance(x, (set, frozenset)):
        return '{' + ','.join(sorted(_name(i) for i in x)) + '}'
    return str(x)


def _declared_events(groups):
    """name -> (controllable, observable) of the events of all the automata,
    in the order of DESlab"""
    found = {}  # name -> event, kinds in the plants, kinds in all the automata
    for index, group in enumerate(groups):
        for A in group:
            if A.empty:
                continue
            if epsilon in A.Sigma:
                raise invalidArgument("'%s' has epsilon transitions, which Supremica does not have"
                                      % A.name)
            for e in A.Sigma:
                name = _name(e)
                if name == ACCEPTING:
                    raise invalidArgument('the event %s is the marking proposition of Supremica'
                                          % name)
                event, plants, kinds = found.setdefault(name, (e, [], []))
                if event != e:
                    raise invalidArgument('the events %r and %r have the same name in Supremica'
                                          % (event, e))
                kind = (e in A.Sigcon, e in A.Sigobs)
                kinds.append(kind)
                if index == 0:
                    plants.append(kind)
    declared, disagree, not_editable = {}, {0: [], 1: []}, []
    for name in sorted(found, key=lambda n: _sortkey(found[n][0])):
        event, plants, kinds = found[name]
        source = plants or kinds
        decl = tuple(any(k[i] for k in source) for i in (0, 1))
        for i in (0, 1):
            if any(k[i] != decl[i] for k in kinds):
                disagree[i].append(name)
        declared[name] = decl
        if not IDENTIFIER.match(name):
            not_editable.append(name)
    for i, (prop, yes, no) in enumerate([('controllability', 'controllable', 'uncontrollable'),
                                         ('observability', 'observable', 'unobservable')]):
        if disagree[i]:
            _warn('the automata do not agree on the %s of the events %s; the module declares %s'
                  % (prop, disagree[i],
                     ', '.join('%s %s' % (n, yes if declared[n][i] else no) for n in disagree[i])))
    if not_editable:
        _warn('the editor of Supremica cannot edit the names of the events %s' % not_editable)
    return declared


def _component_names(groups):
    """names of the components: the names of the automata, as text, unique"""
    used, names = set(), []
    for prefix, group in zip(('G', 'E', 'SUP'), groups):
        group_names = []
        for i, A in enumerate(group, 1):
            name = str(A.name).strip()
            if name in DEFAULT_NAMES:
                name = '%s%d' % (prefix, i)
            elif '$' in name or '\\' in name:
                from ..graphics.texlabels import latex2text
                name = latex2text(name, math=False).strip() or '%s%d' % (prefix, i)
            unique, k = name, 2
            while unique in used:
                unique, k = '%s_%d' % (name, k), k + 1
            used.add(unique)
            group_names.append(unique)
        names.append(group_names)
    return names


def _state_names(A):
    names = {}
    for x in A.X:
        name = _name(x)
        if name in names:
            raise invalidArgument("the states %r and %r of '%s' have the same name in Supremica; "
                                  "rename them with renamestates" % (names[name], x, A.name))
        names[name] = x
    return {x: name for name, x in names.items()}


def _edges(A):
    """transitions grouped by (source, target), in a fixed order"""
    edges = {}
    for x, y, e in A.Graph.edges(keys=True):
        edges.setdefault((x, y), []).append(e)
    order = sorted(edges, key=lambda xy: (_sortkey(xy[0]), _sortkey(xy[1])))
    return [(x, y, sorted(edges[(x, y)], key=_sortkey)) for x, y in order]


def _component(A, kind, name, positions):
    """lines of the SimpleComponent of the automaton A"""
    head = '<SimpleComponent Kind="%s" Name=%s>' % (kind, quoteattr(name))
    if A.empty:
        return [head, '<Graph Deterministic="false"/>', '</SimpleComponent>']
    states = _state_names(A)
    edges = _edges(A)
    lines = [head, '<Graph%s>' % ('' if A.is_dfa() else ' Deterministic="false"')]
    used = {e for _, _, events in edges for e in events}
    blocked = [_name(e) for e in sorted(A.Sigma - used, key=_sortkey)]
    if not A.Xm:
        blocked.insert(0, ACCEPTING)
    if blocked:
        lines += ['<LabelBlock>'] + ['<SimpleIdentifier Name=%s/>' % quoteattr(e) for e in blocked]
        if positions:
            lines += _label_geometry((MARGIN // 4, MARGIN // 4))
        lines.append('</LabelBlock>')
    lines.append('<NodeList>')
    for x in sorted(A.X, key=_sortkey):
        attrs = ('Initial="true" ' if x in A.X0 else '') + 'Name=%s' % quoteattr(states[x])
        body = []
        if x in A.Xm:
            body += ['<EventList>', '<SimpleIdentifier Name=":accepting"/>', '</EventList>']
        if positions:
            body += ['<PointGeometry>', '<Point X="%d" Y="%d"/>' % positions[0][x],
                     '</PointGeometry>'] + _label_geometry(NODE_LABEL)
        if body:
            lines += ['<SimpleNode %s>' % attrs] + body + ['</SimpleNode>']
        else:
            lines.append('<SimpleNode %s/>' % attrs)
    lines.append('</NodeList>')
    if edges:
        lines.append('<EdgeList>')
        for x, y, events in edges:
            lines.append('<Edge Source=%s Target=%s>' % (quoteattr(states[x]), quoteattr(states[y])))
            lines.append('<LabelBlock>')
            lines += ['<SimpleIdentifier Name=%s/>' % quoteattr(_name(e)) for e in events]
            if positions:
                lines += _label_geometry(positions[2][(x, y)])
            lines.append('</LabelBlock>')
            if positions:
                lines += ['<SplineGeometry>', '<Point X="%d" Y="%d"/>' % positions[1][(x, y)],
                          '</SplineGeometry>']
            lines.append('</Edge>')
        lines.append('</EdgeList>')
    lines += ['</Graph>', '</SimpleComponent>']
    return lines


class _NoLayout(Exception):
    """graphviz cannot give the layout (for instance, dot is not installed)"""


def _label_geometry(offset):
    return ['<LabelGeometry Anchor="NW">', '<Point X="%d" Y="%d"/>' % offset, '</LabelGeometry>']


def _layout(A):
    """positions of the states and of the middle points of the edges in the
    layout of graphviz, in the coordinates of the Supremica editor"""
    import graphviz
    from ..graphics.drawing import _rankdir
    states = sorted(A.X, key=_sortkey)
    ids = {x: 'n%d' % i for i, x in enumerate(states)}
    g = graphviz.Digraph(engine='dot')
    # the names of the states are not in the layout of graphviz: more room than in draw
    g.attr(rankdir=_rankdir(A.direction), nodesep=str(max(A.nodesep, MIN_SEP)),
           ranksep=str(max(A.ranksep, MIN_SEP)))
    # Supremica draws the states as small circles with the name beside them
    g.attr('node', shape='circle', fixedsize='true', width='0.15', label='')
    for x in states:
        g.node(ids[x], xlabel=_name(x).replace('\\', '\\\\'))
    edges = _edges(A)
    for x, y, events in edges:
        # Supremica writes the events of an edge one below the other
        g.edge(ids[x], ids[y], label='\\n'.join(_name(e).replace('\\', '\\\\') for e in events))
    try:
        data = json.loads(g.pipe(format='json'))
    except (graphviz.ExecutableNotFound, graphviz.CalledProcessError) as error:
        raise _NoLayout(error)
    x0, y0, x1, y1 = (float(v) for v in data['bb'].split(','))

    def point(text):
        px, py = (float(v) for v in text.split(','))
        return (round(SCALE * (px - x0) + MARGIN), round(SCALE * (y1 - py) + MARGIN))

    by_id = {obj['_gvid']: obj for obj in data['objects']}
    state_of = {ids[x]: x for x in states}
    nodes = {state_of[obj['name']]: point(obj['pos']) for obj in data['objects']}
    handles, labels = {}, {}
    events = {(x, y): names for x, y, names in edges}
    for edge in data.get('edges', []):
        x = state_of[by_id[edge['tail']]['name']]
        y = state_of[by_id[edge['head']]['name']]
        controls = [p for p in edge['pos'].split() if not p.startswith(('s,', 'e,'))]
        hx, hy = handles[(x, y)] = point(_middle(controls))
        # the label is placed by its upper left corner, relative to the middle point
        lx, ly = point(edge['lp'])
        width = CHAR_WIDTH * max(len(_name(e)) for e in events[(x, y)])
        height = LINE_HEIGHT * len(events[(x, y)])
        labels[(x, y)] = (round(lx - width / 2 - hx), round(ly - height / 2 - hy))
    return nodes, handles, labels


def _middle(controls):
    """point in the middle (by length) of a graphviz spline, the sequence of
    control points of cubic Bezier pieces, as 'x,y'"""
    pts = [tuple(float(v) for v in p.split(',')) for p in controls]
    curve = []
    for i in range(0, len(pts) - 3, 3):
        p0, p1, p2, p3 = pts[i:i + 4]
        for k in range(0 if i == 0 else 1, 11):
            t = k / 10
            curve.append(tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t ** 2 * c
                               + t ** 3 * d for a, b, c, d in zip(p0, p1, p2, p3)))
    if not curve:
        curve = pts
    lengths = [0.0]
    for a, b in zip(curve, curve[1:]):
        lengths.append(lengths[-1] + ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5)
    half = lengths[-1] / 2
    i = next(k for k, s in enumerate(lengths) if s >= half)
    return '%f,%f' % curve[i]
