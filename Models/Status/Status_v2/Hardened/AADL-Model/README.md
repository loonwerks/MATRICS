# AADL Model

AADL model of the status model.

1. Install OSATE with AGREE, Resolute, and HAMR by installing via the FMIDE
   1. Install [Sireum](https://sireum.org/getting-started/)
   2. Install FMIDE:

          "${SIREUM_HOME}/bin/install/fmide.cmd"

2. Open the FMIDE and select `File` >> `Import` >> `General` >> `Existing Projects into Workspace` >> `Next`.
3. Click `Browse...`, select this folder as the root directory, and click `Finish`.
4. Run AGREE by navigating to `HardenedSW.aadl`, right-clicking on `system implementation SW_seL4.hardened`, and selecting `AGREE` >> `Verify Single Layer`.

   ** This will take a while due to the large data arrays present in the model.
5. Run Resolute by navigating to `GroundStation.aadl`, right-clicking on `system implementation GroundStation.Impl`, and selecting `Resolute`.
6. The [Ground-Station](../Ground-Station/) implementation was created with the help of HAMR. Run HAMR by navigating to `GroundStation.aadl`, placing your cursor on `system implementation GroundStation.Impl`, pressing `HAMR` on the top toolbox, and clicking `Run`.
