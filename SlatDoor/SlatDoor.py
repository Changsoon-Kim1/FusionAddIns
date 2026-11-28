# SlatDoor - Autodesk Fusion add-in
# 간살(살대)의 방향(세로/가로), W x H x D, 개수, 배치 폭을 입력하면
# 배치 폭 안에 균등 간격으로 살을 배치해 개별 솔리드 바디로 만들어 줍니다.
#
# 좌표: 정면도(XY 평면) 기준, 원점 = 왼쪽 아래
#   세로살: X 방향으로 늘어서고, Y 방향이 길이 H
#   가로살: Y 방향으로 늘어서고, X 방향이 길이 H
#   Z = 살 두께 D (돌출 방향)
#   W = 살 폭(늘어서는 방향의 치수)
# 간격 = (배치 폭 - 개수 x W) / (개수 - 1)

import adsk.core
import adsk.fusion
import traceback

CMD_ID = 'SlatDoor_CreateSlats'
CMD_NAME = '간살 문'
CMD_DESC = '세로 간살을 W x H x D, 개수, 간격으로 만들어 개별 솔리드 바디로 생성합니다.'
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
            _ui.messageBox('간살 문 애드인 시작 실패:\n{}'.format(traceback.format_exc()))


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
            _ui.messageBox('간살 문 애드인 종료 실패:\n{}'.format(traceback.format_exc()))


# ---------------------------------------------------------------- 입력값 읽기
_driver = 'span'   # 마지막에 사용자가 직접 입력한 기준: 'span'(배치 폭) 또는 'gap'(간격)


def _read(inputs):
    """입력값을 내부 단위(cm)로 돌려줌.
    기준이 배치 폭이면 간격을 계산하고, 기준이 간격이면 배치 폭을 계산한다."""
    p = {
        'vertical': inputs.itemById('direction').selectedItem.name == '세로',
        'w': inputs.itemById('slat_w').value,
        'h': inputs.itemById('slat_h').value,
        'd': inputs.itemById('slat_d').value,
        'n': inputs.itemById('count').value,
        'new_comp': inputs.itemById('new_comp').value,
        'driver': _driver,
    }
    n, w = p['n'], p['w']
    if n == 1:
        p['gap'] = 0.0
        p['span'] = max(inputs.itemById('span').value, w) if _driver == 'span' else w
        p['start'] = (p['span'] - w) / 2.0   # 1개면 가운데
    elif _driver == 'span':
        p['span'] = inputs.itemById('span').value
        p['gap'] = (p['span'] - n * w) / (n - 1)
        p['start'] = 0.0
    else:
        p['gap'] = inputs.itemById('gap').value
        p['span'] = n * w + (n - 1) * p['gap']
        p['start'] = 0.0
    return p


def _summary_text(p):
    if p['n'] > 1 and p['gap'] <= 1e-9:
        return '⚠ 간격이 0 이하입니다. 배치 폭을 늘리거나 개수/폭을 줄이세요.'
    base = '배치 폭 {:.2f} mm  |  간격 {:.2f} mm  |  중심 간 {:.2f} mm'.format(
        p['span'] * 10.0, p['gap'] * 10.0, (p['w'] + p['gap']) * 10.0)
    return base + ('  (기준: ' + ('배치 폭' if p['driver'] == 'span' else '간격') + ')')


def _sync_fields(inputs, p):
    """기준이 아닌 쪽 입력칸을 계산값으로 갱신."""
    if p['driver'] == 'span':
        inputs.itemById('gap').value = p['gap']
    else:
        inputs.itemById('span').value = p['span']


# ---------------------------------------------------------------- 모델 생성
def build_slats(p):
    design = adsk.fusion.Design.cast(_app.activeProduct)
    if not design:
        raise RuntimeError('디자인 작업공간에서 실행해 주세요.')

    w, h, d, gap, n = p['w'], p['h'], p['d'], p['gap'], p['n']
    vertical = p['vertical']

    # 대상 컴포넌트
    comp = design.activeComponent
    if p['new_comp']:
        try:
            occ = comp.occurrences.addNewComponent(adsk.core.Matrix3D.create())
            comp = occ.component
            comp.name = '간살문 {} {}개 ({:g}x{:g}x{:g})'.format(
                '세로' if vertical else '가로', n, w * 10, h * 10, d * 10)
        except RuntimeError:
            # 파트 디자인 문서는 컴포넌트를 하나만 가질 수 있음 → 현재 컴포넌트에 생성
            comp = design.activeComponent

    # 정면 스케치: 살 n개를 직사각형으로
    sketch = comp.sketches.add(comp.xYConstructionPlane)
    sketch.name = '간살 정면'
    sketch.isComputeDeferred = True
    lines = sketch.sketchCurves.sketchLines
    pitch = w + gap
    P = adsk.core.Point3D.create
    for i in range(n):
        a = p['start'] + i * pitch
        if vertical:   # 세로살: X로 늘어서고 Y가 길이
            lines.addTwoPointRectangle(P(a, 0, 0), P(a + w, h, 0))
        else:          # 가로살: Y로 늘어서고 X가 길이
            lines.addTwoPointRectangle(P(0, a, 0), P(h, a + w, 0))
    sketch.isComputeDeferred = False

    profiles = adsk.core.ObjectCollection.create()
    for prof in sketch.profiles:
        profiles.add(prof)

    # 두께 D 만큼 돌출 → 살마다 새 바디
    extrudes = comp.features.extrudeFeatures
    ext_input = extrudes.createInput(
        profiles, adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    ext_input.setDistanceExtent(False, adsk.core.ValueInput.createByReal(d))
    ext = extrudes.add(ext_input)
    ext.name = '간살 돌출'

    # 세로살은 왼쪽부터, 가로살은 위에서부터 간살_01, 간살_02 ...
    bodies = [ext.bodies.item(i) for i in range(ext.bodies.count)]
    if vertical:
        bodies.sort(key=lambda b: b.boundingBox.minPoint.x)
    else:
        bodies.sort(key=lambda b: -b.boundingBox.maxPoint.y)
    for i, body in enumerate(bodies):
        body.name = '간살_{:02d}'.format(i + 1)

    return len(bodies)


# ---------------------------------------------------------------- 이벤트 핸들러
class CommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            cmd = adsk.core.CommandCreatedEventArgs.cast(args).command
            cmd.okButtonText = '만들기'
            inputs = cmd.commandInputs
            vi = adsk.core.ValueInput.createByString

            direction = inputs.addDropDownCommandInput(
                'direction', '살 방향',
                adsk.core.DropDownStyles.TextListDropDownStyle)
            direction.listItems.add('세로', True)
            direction.listItems.add('가로', False)
            inputs.addValueInput('slat_w', '살 폭 (W)', 'mm', vi('15 mm'))
            inputs.addValueInput('slat_h', '살 길이 (H)', 'mm', vi('50 mm'))
            inputs.addValueInput('slat_d', '살 두께 (D)', 'mm', vi('12 mm'))
            inputs.addIntegerSpinnerCommandInput('count', '개수', 1, 500, 1, 16)
            global _driver
            _driver = 'span'
            span = inputs.addValueInput('span', '배치 폭 (전체 폭)', 'mm', vi('465 mm'))
            span.tooltip = ('첫 살 바깥면부터 마지막 살 바깥면까지. 이 값을 입력하면 간격이 균등하게 자동 계산됩니다.\n'
                            '세로살이면 가로 폭, 가로살이면 세로 높이.')
            gap = inputs.addValueInput('gap', '살 사이 간격', 'mm', vi('15 mm'))
            gap.tooltip = '이 값을 입력하면 배치 폭이 자동 계산됩니다.'
            nc = inputs.addBoolValueInput('new_comp', '새 컴포넌트에 만들기', True, '', True)
            nc.tooltip = '파트 디자인 문서에서는 컴포넌트를 추가할 수 없어 현재 컴포넌트에 만들어집니다.'
            summary = inputs.addTextBoxCommandInput('summary', '계산', '', 1, True)
            summary.text = _summary_text(_read(inputs))

            for handler, event in (
                    (ExecuteHandler(), cmd.execute),
                    (PreviewHandler(), cmd.executePreview),
                    (InputChangedHandler(), cmd.inputChanged),
                    (ValidateHandler(), cmd.validateInputs)):
                event.add(handler)
                _handlers.append(handler)
        except:
            _ui.messageBox('명령 생성 실패:\n{}'.format(traceback.format_exc()))


class ExecuteHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        try:
            build_slats(_read(args.command.commandInputs))
        except:
            _ui.messageBox('간살 생성 실패:\n{}'.format(traceback.format_exc()))


class PreviewHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        try:
            build_slats(_read(args.command.commandInputs))
            # 미리보기 결과를 그대로 확정 결과로 사용
            adsk.core.CommandEventArgs.cast(args).isValidResult = True
        except:
            pass


class InputChangedHandler(adsk.core.InputChangedEventHandler):
    def notify(self, args):
        try:
            global _driver
            ev = adsk.core.InputChangedEventArgs.cast(args)
            inputs = ev.inputs
            if ev.input.id in ('span', 'gap'):
                _driver = ev.input.id      # 방금 입력한 쪽이 기준
            p = _read(inputs)
            _sync_fields(inputs, p)
            inputs.itemById('summary').text = _summary_text(p)
        except:
            pass


class ValidateHandler(adsk.core.ValidateInputsEventHandler):
    def notify(self, args):
        try:
            ev = adsk.core.ValidateInputsEventArgs.cast(args)
            inputs = ev.inputs
            ok = all(inputs.itemById(k).isValidExpression
                     for k in ('slat_w', 'slat_h', 'slat_d', 'span', 'gap'))
            if ok:
                p = _read(inputs)
                ok = p['w'] > 0 and p['h'] > 0 and p['d'] > 0 and p['n'] >= 1
                # 간격이 0 이하면 살이 붙거나 겹쳐 한 바디로 합쳐지므로 막음
                if ok and p['n'] > 1:
                    ok = p['gap'] > 1e-6
                elif ok:
                    ok = p['span'] >= p['w']
            ev.areInputsValid = ok
        except:
            pass
