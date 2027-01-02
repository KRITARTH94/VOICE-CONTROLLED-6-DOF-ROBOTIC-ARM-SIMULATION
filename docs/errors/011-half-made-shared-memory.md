# 011: The simulation never got ready

**Where:** 2027-01-02, phase 13, after commit e417007

**What I did:** `./run_demo.sh --headless --no-mic --scripted`, twice, and then `scripts/sim.sh start`.

**What happened:**
```
The simulation did not get ready in 2 minutes. See logs/sim.log.
```
`logs/sim.log` had only the 7 lines "process started", nothing from the programs themselves. Ten minutes before, the same start had worked.

**Cause:** the file `/dev/shm/fastdds_port7000` was 0 bytes long (normal: 52400). A program had been stopped at the moment it was creating it. Fast DDS
uses this file to find other programs, so every new ROS program opened it and waited for it to be finished. Proof: all programs had it open
(`/proc/<pid>/fd`) with their main thread in `hrtimer_nanosleep`. Without shared memory everything was ready in 9 s, with the file still there.

**What I tried:**
1. Once more: the same.
2. `fastdds shm clean` (the fix of error 005): reported "0 in use", but didn't see this file.
3. Another `ROS_DOMAIN_ID`: the same, because the name with 7000 is used by every domain.
4. `FASTDDS_BUILTIN_TRANSPORTS=UDPv4`: no effect, because `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` adds shared memory again.

**Fix:** `config/fastdds.xml` and `env.sh`: ROS messages go over UDP on 127.0.0.1, without shared memory. The traffic still stays inside the
computer. The simulation runs at 1.00 of real time as before. `sim.sh` no longer cleans shared memory. This also ends error 005 for good.

**How to avoid it:** Look at what a waiting program has open before guessing.
