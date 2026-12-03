print("placeholder")
import shutil,sys,bpy
a=sys.argv[sys.argv.index("--")+1:]
bpy.ops.wm.save_as_mainfile(filepath=a[1], compress=True)
