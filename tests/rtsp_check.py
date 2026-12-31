import sys, pathlib, tempfile, subprocess as sp, json, time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import relay
with tempfile.TemporaryDirectory() as d:
    f=pathlib.Path(d)/'src.yml'
    f.write_text(json.dumps(dict(rtspAddress='127.0.0.1:18554',rtspTransports=['tcp'],rtmp=False,hls=False,webrtc=False,srt=False,paths={'test':{}})))
    server=sp.Popen([relay.ROOT/'mediamtx',f],stdout=sp.DEVNULL)
    time.sleep(.5)
    src='rtsp://127.0.0.1:18554/test'
    cam=sp.Popen('ffmpeg -v error -re -f lavfi -i testsrc2=size=640x360:rate=30 -c:v libx264 -preset ultrafast -tune zerolatency -g 15 -f rtsp -rtsp_transport tcp'.split()+[src])
    r=relay.Relay('192.168.2.119')
    try:
        for mode,width in [('fast360',640),('fast720',1280),('copy',640),('720p',1280),('safe',640),('low',640),('legacy',640)]:
            if mode in ('low','legacy'):
                r.close()
                r.policy['output']='udp' if mode=='low' else 'tcp'
            r.sync({'a':dict(url=src,transport='tcp',relay=mode,ptz=1)})
            time.sleep(1.3)
            print("Readers",r.counts,flush=True)
            print(r.state,flush=True)
            transport='udp' if mode=='low' else 'tcp'
            data=sp.check_output(f'ffprobe -v error -analyzeduration 500000 -rtsp_transport {transport} -show_entries stream=codec_name,width,height,profile,r_frame_rate -of json rtsp://127.0.0.1:8554/cam1'.split(),timeout=23)
            info=json.loads(data)['streams'][0]
            print(mode,info,flush=True)
            if mode!='copy':
                assert info['height']==relay.PROFILES[mode][1] and info['r_frame_rate']==str(relay.PROFILES[mode][2])+'/1'
            assert json.loads(data)['streams'][0]['width']==width
        for auth in [False,True]:
            if auth:
                r.close()
                r.policy.update(auth=True,user="test",password="demo123")
                r.sync({'a':dict(url=src,transport='tcp',relay='copy',ptz=1)})
                time.sleep(1)
                denied=sp.run("ffprobe -v error -rtsp_transport tcp rtsp://127.0.0.1:8554/cam1".split(),capture_output=True,timeout=10)
                assert b'401' in denied.stderr,denied.stderr
            prefix="test:demo123@" if auth else ""
            reader=sp.Popen(("ffmpeg -v error -rtsp_transport tcp -i rtsp://"+prefix+"127.0.0.1:8554/cam1 -f null -").split())
            try:
                for _ in range(60):
                    if (r.counts or {}).get('cam1')==1: break
                    time.sleep(.2)
                print('auth',auth,'readers',r.counts,flush=True)
                assert r.counts['cam1']==1
            finally:
                print(r.sessions,flush=True)
                reader.kill()
                reader.wait()
    finally:
        r.close()
        cam.terminate()
        cam.wait(3)
        server.terminate()
        server.wait(3)
