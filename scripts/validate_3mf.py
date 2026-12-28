"""Check the packaged print projects, including the transforms read by the slicer."""
from io import BytesIO
import json
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np


def _metadata(element):
    return {node.get('key'): node.get('value') for node in element.findall('metadata')}


def validate_3mf(data, meshes, paints, bed_size):
    split = len(meshes) > 1
    with ZipFile(BytesIO(data)) as archive:
        config = ET.fromstring(archive.read('Metadata/model_settings.config'))
        model = ET.fromstring(archive.read('3D/3dmodel.model'))
        if split:
            settings = json.loads(archive.read('Metadata/project_settings.config'))
            if (settings['filament_type'] != ['PLA', 'TPU']
                    or settings['filament_settings_id'] != ['', '']
                    or {'filament_vendor', 'filament_ids', 'nozzle_temperature',
                        'filament_flow_ratio', 'filament_max_volumetric_speed'} & settings.keys()):
                raise ValueError('Expected PLA and TPU without filament preset dependencies')

    resources = {o.get('id'): o for o in model.find('{*}resources')}
    objects = {o.get('id'): _metadata(o) for o in config.findall('object')}
    plates = config.findall('plate')
    expected = [list(meshes)]
    if split:
        expected = [['adapter-body-split-front'], ['adapter-body-split-rear'],
                    ['butterfly-key-top', 'butterfly-key-cavity', 'butterfly-key-cavity'],
                    ['latch']]
        if len(plates) != 4:
            raise ValueError('Expected four plates')
    instances = {}
    for item in model.find('{*}build'):
        instances.setdefault(item.get('objectid'), []).append(item)
    for i, names in enumerate(expected):
        bounds = []
        if split:
            members = [_metadata(node) for node in plates[i].findall('model_instance')]
        else:
            members = [dict(object_id=next(iter(objects)), instance_id=0)]
        for name, member in zip(names, members, strict=True):
            key = member['object_id']
            obj = resources[key]
            opts = objects[key]
            if obj.get('name') != name:
                raise ValueError(f'Unexpected object on plate {i + 1}, expected {name}')
            if split and (opts['extruder'] != ('2' if i == 3 else '1')
                          or opts['wall_loops'] != ('3' if i == 1 else '4')):
                raise ValueError(f'Incorrect print settings for {name}')
            if split or name == 'latch':
                density = '10%' if name == 'adapter-body-split-rear' else '20%'
                if opts['sparse_infill_density'] != density or opts['sparse_infill_pattern'] != 'gyroid':
                    raise ValueError(f'Incorrect infill for {name}')
            item = instances[key][int(member['instance_id'])]
            transform = np.fromstring(item.get('transform'), sep=' ').reshape(4, 3)
            scale = {'butterfly-key-top': .99, 'butterfly-key-cavity': .995}.get(name, 1)
            if not np.array_equal(transform[:3], scale * np.eye(3)):
                raise ValueError(f'Unexpected print scale or rotation for {name}')
            component = obj.find('{*}components/{*}component')
            mesh = resources[component.get('objectid')].find('{*}mesh')
            vertices = np.array([[v.get(axis) for axis in 'xyz'] for v in mesh.find('{*}vertices')],
                                dtype=float)
            if name in paints:
                actual = np.fromiter((t.get('paint_supports') == '4'
                                      for t in mesh.find('{*}triangles')), dtype=bool)
                a, b, c = meshes[name].transpose(1, 0, 2)
                valid = (a != b).any(1) & (a != c).any(1) & (b != c).any(1)
                if not np.array_equal(actual, paints[name][valid]):
                    raise ValueError(f'Incorrect support paint for {name}')
            points = vertices * scale + transform[3]
            points[:, :2] -= np.array([i % 2, -(i // 2)]) * bed_size * 1.2
            low, high = points.min(0), points.max(0)
            if abs(low[2]) > .001 or low[:2].min() < 0 or high[:2].max() > bed_size:
                raise ValueError(f'{name} is off plate {i + 1}')
            if 'brim_width' in opts:
                bottom = points[points[:, 2] <= .28, :2]
                if min(bottom.min(), bed_size - bottom.max()) < float(opts['brim_width']) + .99:
                    raise ValueError(f'{name} has insufficient brim clearance')
            for start, end in bounds:
                if np.all((low[:2] < end) & (high[:2] > start)):
                    raise ValueError(f'{name} overlaps another part')
            bounds.append((low[:2], high[:2]))
    if sum(map(len, instances.values())) != sum(map(len, expected)):
        raise ValueError('Unexpected number of build items')
