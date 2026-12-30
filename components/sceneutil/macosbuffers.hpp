#ifndef OPENMW_COMPONENTS_SCENEUTIL_MACOSBUFFERS_H
#define OPENMW_COMPONENTS_SCENEUTIL_MACOSBUFFERS_H

#include <osg/GraphicsThread>

namespace SceneUtil
{
    /// Works around the slow OpenGL driver of macOS: geometry goes to vertex buffers instead of display lists, and
    /// updating a buffer gives it a new storage. The driver answers rewriting a part of a buffer which is still used
    /// for drawing by flushing all pending commands, and particles and animated meshes do it hundreds of times per
    /// frame.
    /// Has to be created before the viewer is realized.
    class MacOSBuffersOperation : public osg::GraphicsOperation
    {
    public:
        MacOSBuffersOperation();

        void operator()(osg::GraphicsContext* graphicsContext) override;
    };
}

#endif
