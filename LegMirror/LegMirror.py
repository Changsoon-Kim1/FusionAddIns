# LegMirror - Autodesk Fusion add-in
# 사각 가구의 다리 1개(솔리드 바디)를 선택하고, 가로 중간 평면 / 세로 중간 평면을
# 선택해 실행하면
#   1) 바디를 '가로 중간 평면'으로 미러링  → 2개
#   2) 그 2개를 '세로 중간 평면'으로 미러링 → 4개
# 로 다리 4개 세트를 만들어 줍니다. (미러 결과는 원본과 별개의 새 바디)

import adsk.core
import adsk.fusion
import traceback

CMD_ID = 'LegMirror_MirrorLegs'
CMD_NAME = '다리 4개 미러'
CMD_DESC = '다리 바디 1개를 가로 중간 평면, 세로 중간 평면으로 차례로 미러링해 4개 세트를 만듭니다.'
PANEL_ID = 'SolidCreatePanel'          # 디자인 > 솔리드 > 작성(CREATE) 패널
RESOURCE_DIR = './resources'

_app = None
_ui = None
_handlers = []


# ---------------------------------------------------------------- 애드인 시작/종료
def run(context):
    global _app, _ui
    try:
        _app = adsk.core.Application.get()
        _ui = _app.userInterface

        cmd_def = _ui.commandDefinitions.itemById(CMD_ID)
        if not cmd_def:
            cmd_def = _ui.commandDefinitions.addButtonDefinition(
                CMD_ID, CMD_NAME, CMD_DESC, RESOURCE_DIR)

        on_created = CommandCreatedHandler()
        cmd_def.commandCreated.add(on_created)
        _handlers.append(on_created)

        panel = _ui.allToolbarPanels.itemById(PANEL_ID)
        if panel and not panel.controls.itemById(CMD_ID):
            panel.controls.addCommand(cmd_def)
    except:
        if _ui:
            _ui.messageBox('LegMirror 시작 실패:\n{}'.format(traceback.format_exc()))


def stop(context):
    try:
        panel = _ui.allToolbarPanels.itemById(PANEL_ID)
        if panel:
            ctrl = panel.controls.itemById(CMD_ID)
            if ctrl:
                ctrl.deleteMe()
        cmd_def = _ui.commandDefinitions.itemById(CMD_ID)
        if cmd_def:
            cmd_def.deleteMe()
    except:
        if _ui:
            _ui.messageBox('LegMirror 종료 실패:\n{}'.format(traceback.format_exc()))


# ---------------------------------------------------------------- 모델 생성
def _mirror(comp, entities, plane, name):
    """entities(바디 목록)를 plane 기준으로 미러링해 새 바디를 만든다."""
    coll = adsk.core.ObjectCollection.create()
    for e in entities:
        coll.add(e)
    mirrors = comp.features.mirrorFeatures
    mi = mirrors.createInput(coll, plane)
    feat = mirrors.add(mi)
    feat.name = name
    return feat


def mirror_legs(body, plane_h, plane_v):
    base = body.name
    comp = body.parentComponent

    # 1차: 가로 중간 평면 기준 → 원본 + 미러 = 2개
    m1 = _mirror(comp, [body], plane_h, '다리 미러1 (가로 평면)')
    first = [m1.bodies.item(i) for i in range(m1.bodies.count)]

    # 2차: 2개 모두 세로 중간 평면 기준 → 4개
    m2 = _mirror(comp, [body] + first, plane_v, '다리 미러2 (세로 평면)')
    second = [m2.bodies.item(i) for i in range(m2.bodies.count)]

    # 이름 정리 (m2.bodies 순서는 입력 순서: [원본, 1차 미러])
    names1 = ['{}_가로미러'.format(base)]
    names2 = ['{}_세로미러'.format(base), '{}_대각미러'.format(base)]
    for b, nm in zip(first, names1):
        b.name = nm
    for b, nm in zip(second, names2):
        b.name = nm
    return 1 + len(first) + len(second)


def _selected(inputs, key):
    sel = inputs.itemById(key)
    return sel.selection(0).entity if sel.selectionCount == 1 else None


# ---------------------------------------------------------------- 이벤트 핸들러
class CommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            cmd = adsk.core.CommandCreatedEventArgs.cast(args).command
            cmd.okButtonText = '미러'
            inputs = cmd.commandInputs

            s = inputs.addSelectionInput('body', '다리 바디', '미러할 솔리드 바디 1개를 선택')
            s.addSelectionFilter('SolidBodies')
            s.setSelectionLimits(1, 1)

            for key, label, tip in (
                    ('plane_h', '가로 중간 평면 (1차 미러)', '가로 방향 중간에 놓인 작업 평면. 먼저 이 평면으로 미러링합니다.'),
                    ('plane_v', '세로 중간 평면 (2차 미러)', '세로 방향 중간에 놓인 작업 평면. 2개를 이 평면으로 한 번 더 미러링합니다.')):
                p = inputs.addSelectionInput(key, label, tip)
                p.addSelectionFilter('ConstructionPlanes')
                p.addSelectionFilter('PlanarFaces')
                p.setSelectionLimits(1, 1)
                p.tooltip = tip

            for handler, event in (
                    (ExecuteHandler(), cmd.execute),
                    (PreviewHandler(), cmd.executePreview),
                    (ValidateHandler(), cmd.validateInputs)):
                event.add(handler)
                _handlers.append(handler)
        except:
            _ui.messageBox('명령 생성 실패:\n{}'.format(traceback.format_exc()))


class ExecuteHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        try:
            inputs = args.command.commandInputs
            mirror_legs(_selected(inputs, 'body'),
                        _selected(inputs, 'plane_h'),
                        _selected(inputs, 'plane_v'))
        except:
            _ui.messageBox('미러링 실패:\n{}'.format(traceback.format_exc()))


class PreviewHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        try:
            inputs = args.command.commandInputs
            mirror_legs(_selected(inputs, 'body'),
                        _selected(inputs, 'plane_h'),
                        _selected(inputs, 'plane_v'))
            adsk.core.CommandEventArgs.cast(args).isValidResult = True
        except:
            pass


class ValidateHandler(adsk.core.ValidateInputsEventHandler):
    def notify(self, args):
        try:
            ev = adsk.core.ValidateInputsEventArgs.cast(args)
            inputs = ev.inputs
            body = _selected(inputs, 'body')
            ph = _selected(inputs, 'plane_h')
            pv = _selected(inputs, 'plane_v')
            ok = body is not None and ph is not None and pv is not None
            if ok and ph == pv:
                ok = False          # 같은 평면을 두 번 고르면 4개가 안 나옴
            ev.areInputsValid = ok
        except:
            pass
