"""The things on the table: sizes, start places and their Gazebo models. Also how far the fingers open for them."""
TABLE_TOP = 0.040

CUBE_SIZE, CUBE_MASS = 0.04, 0.08
CUBE_REST_Z = TABLE_TOP + CUBE_SIZE / 2
CUBES = {  # name: (x, y, colour)
    'red_cube': (0.45, 0.20, '0.85 0.10 0.10 1'),
    'green_cube': (0.45, 0.00, '0.10 0.65 0.15 1'),
    'blue_cube': (0.45, -0.20, '0.10 0.25 0.85 1'),
}

# How far each finger opens (m). In Gazebo a finger pushed exactly onto its end stop (0 or 0.04 m) stays
# stuck, so stay inside. GRIP is 2 mm less than half the cube; closing fully made it creep.
OPEN, CLOSED, GRIP = 0.038, 0.001, CUBE_SIZE / 2 - 0.002

# The loose box for the obstacle test in Phase 6. It is only spawned when needed.
OBSTACLE = 'obstacle'
OBSTACLE_SIZE, OBSTACLE_MASS = (0.08, 0.08, 0.30), 0.5

# Walls that can be added by voice: name -> (x, y). They stand loose on the table, like everything else.
WALL_SIZE, WALL_MASS = (0.18, 0.03, 0.25), 1.5
WALLS = {'wall_left': (0.27, 0.12), 'wall_middle': (0.31, 0.0), 'wall_right': (0.27, -0.12)}

ALL_OBJECTS = [*CUBES, OBSTACLE, *WALLS]


def box_sdf(name, size, mass, colour, friction=1.5):
    """Gazebo model of a solid box."""
    sx, sy, sz = size
    ixx, iyy, izz = (mass * (a * a + b * b) / 12 for a, b in ((sy, sz), (sx, sz), (sx, sy)))
    shape = f'<geometry><box><size>{sx} {sy} {sz}</size></box></geometry>'
    return f'''<sdf version="1.10"><model name="{name}">
      <link name="link">
        <inertial><mass>{mass}</mass>
          <inertia><ixx>{ixx}</ixx><iyy>{iyy}</iyy><izz>{izz}</izz></inertia></inertial>
        <collision name="collision">{shape}
          <surface><friction><ode><mu>{friction}</mu><mu2>{friction}</mu2></ode></friction></surface></collision>
        <visual name="visual">{shape}
          <material><ambient>{colour}</ambient><diffuse>{colour}</diffuse></material></visual>
      </link>
    </model></sdf>'''


def cube_sdf(name):
    return box_sdf(name, (CUBE_SIZE,) * 3, CUBE_MASS, CUBES[name][2])


def wall_sdf(name):
    return box_sdf(name, WALL_SIZE, WALL_MASS, '0.55 0.35 0.75 1', friction=0.8)


def obstacle_sdf():
    return box_sdf(OBSTACLE, OBSTACLE_SIZE, OBSTACLE_MASS, '0.90 0.75 0.10 1', friction=0.8)
