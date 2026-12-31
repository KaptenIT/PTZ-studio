import sys,pathlib,subprocess as sp,time,tempfile,json
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import bridge
with tempfile.TemporaryDirectory() as d:
    p=pathlib.Path(d)/'data.json'
    p.write_text(json.dumps({'one':dict(name='Live',url='rtsp://127.0.0.1:8554/source',enabled=False),'two':dict(name='Offline',url='rtsp://127.0.0.1:1/test',enabled=False)}))
    m=bridge.Manager(p,'127.0.0.1')
    try:
        m.set_grid(dict(web=True,rtsp=True,slots=['one','two']))
        time.sleep(1)
        # Reuse an independent source server
        f=p.with_name('input.yml')
        f.write_text(json.dumps(dict(rtspAddress='127.0.0.1:18554',rtspTransports=['tcp'],rtmp=False,hls=False,webrtc=False,srt=False,paths={'test':{}})))
        srv=sp.Popen([bridge.ROOT/'mediamtx',f],stdout=sp.DEVNULL)
        time.sleep(.5)
        src='rtsp://127.0.0.1:18554/test'
        cam=sp.Popen('ffmpeg -v error -re -f lavfi -i testsrc2=size=640x360:rate=25 -c:v libx264 -preset ultrafast -tune zerolatency -g 12 -f rtsp -rtsp_transport tcp'.split()+[src])
        try:
            time.sleep(.8)
            m.change('edit','one',{'url':src})
            m.grid.view_until=time.monotonic()+20
            time.sleep(6)
            print(m.grid.status,m.grid.rates,flush=True)
            out=sp.check_output('ffprobe -v error -rtsp_transport tcp -analyzeduration 1000000 -show_entries stream=codec_name,width,height,r_frame_rate -of json rtsp://127.0.0.1:8554/multiview'.split(),timeout=12)
            print(out,m.grid.status,m.grid.rates,flush=True)
            print(m.grid.errors);assert 'two' in m.grid.errors and 'one' not in m.grid.errors
            assert m.grid.jpeg and 'one' in m.grid.frames and 'two' not in m.grid.frames
            assert b'25/1' in out
        finally:
            cam.kill();cam.wait();srv.kill();srv.wait()
    finally: m.close()
